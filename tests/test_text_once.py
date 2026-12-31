"""Text shown to a person goes through the one place, once (queue row TX-1; class E of the systemic guards plan, guard 7
is its table).

The table: each source of text that a person or a project controls, crossed with each output it reaches, a cell per
pair. A cell plants a marker that holds an escape sequence, U+202E, U+200B, a tab and a backslash; in an output for a
person the marker appears as headrace.visible writes it, escaped exactly once (a backslash of its escapes is never doubled
again), and no hidden character is in the text; in JSON it is the raw text in check's and rules check's (graph
validate's messages are escaped where composed: two rules today, queue row TX-2). The first cells are the row's
three red ones: the paths after `path does not exist:` and `report generated:` printed raw, the caret of a YAML error
one column left after a tab, and `rules check` doubling the backslash of `'\\t'` where `check` writes it once.

Round 2 (the lead's ruling 2 on the review of a2c577c8): a line feed in a path a person names never starts a line of
the output, at every command of cli.py, cli_commands.py and cli_output_file.py that takes a path.

Round 3 (the lead's ruling of w41): the table denies by default in behaviour, not by reading the source. The walk,
tests/test_text_once_walk.py, runs every command the parser has with a hostile value in every place a person types one,
and reads what a person sees; a new command or a new option is walked without being listed here.
"""
import json
import re
import sys
from pathlib import Path
from typing import Callable, NamedTuple

import pytest
import yaml

from headrace import cli, tree_sitter_parser, ts_worker
from headrace.visible import visible, visible_char

# The marker of a name: an escape sequence, U+202E, U+200B, a tab and a backslash (before q: no escape of visible's)
MARKER = "m\x1b[31m‮​\t\\q"
HIDDEN = ("\x1b", "‮", "​", "\t")
# A line feed in a value, before words Headrace's own lines start with (round 2's ruling 2)
FORGED = "\nerror: FORGED"
# The escapes of the hostile values written twice: a backslash of an escape doubled again (computed from both values)
TWICE = tuple(sorted({"\\" + visible_char(c) for c in MARKER + FORGED if visible_char(c) != c}))


@pytest.fixture(autouse=True)
def no_worker(monkeypatch):
    """No test here starts the tree-sitter worker process (so the file runs on any host)"""
    def refuse(*args, **kwargs):
        raise AssertionError("the tree-sitter worker process was asked for")

    monkeypatch.setattr(tree_sitter_parser, "TREE_SITTER_AVAILABLE", False)
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", None)
    monkeypatch.setattr(ts_worker.TreeSitterWorker, "_ensure_started", refuse)


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "p"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "a.py").write_text("value = 1\n", encoding="utf-8")
    monkeypatch.chdir(root)
    return root


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *map(str, argv)])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _rules(root: Path, text: str) -> None:
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def _for_person(text: str, named: str) -> None:
    """named, a text that holds the marker, is in text as visible writes it, escaped once, and no hidden character is"""
    assert visible(named) in text, text
    assert not [c for c in HIDDEN if c in text], text
    assert not [twice for twice in TWICE if twice in text], text
    assert not [c for c in text if c != "\n" and visible_char(c) != c], text  # anything visible escapes


# ---------- The table: a source of text x an output ----------

class Cell(NamedTuple):
    source: str
    output: str
    # (root, tmp_path) -> (argv, the stream that holds the text: "out" or "err", the named text that holds the marker)
    make: Callable


def _missing(command: str):
    def make(root, tmp_path):
        named = str(tmp_path / f"gone{MARKER}")
        return (command, named), "err", named
    return make


def _not_a_directory(command: str):
    def make(root, tmp_path):
        named = tmp_path / f"file{MARKER}"
        named.write_text("x\n", encoding="utf-8")
        return (command, named), "err", str(named)
    return make


def _empty_directory(command: str):
    """An existing directory with no code file and no project marker in it: check names it twice, when it takes it as
    the project root (headrace.project_roots) and when it found nothing to check"""
    def make(root, tmp_path):
        named = tmp_path / f"empty{MARKER}"
        named.mkdir()
        return (command, named), "err", str(named)
    return make


def _external_graph_link(root, tmp_path):
    """The project's graphify-out/graph.json a symbolic link to a file of the project whose name holds the marker, which
    cannot be read as a graph: sync auto names the file the link leads to (the first cell whose source the project
    controls, not a person: the look of round 3, M2)"""
    named = f"t{MARKER}.json"
    (root / named).write_text("[]", encoding="utf-8")
    (root / "graphify-out").mkdir()
    try:
        (root / "graphify-out" / "graph.json").symlink_to(root / named)
    except OSError as error:  # a system that does not let this user make a link (Windows without the right)
        pytest.skip(f"a symbolic link cannot be made here: {error}")
    return ("sync", "auto", "--force", "--path", root), "out", named


def _refused_name(command: str):
    """A name the file system refuses (longer than a file name may be), so the path is answered as one that cannot be accessed"""
    def make(root, tmp_path):
        named = str(tmp_path / (MARKER + "x" * 300))
        return (command, named), "err", named
    return make


def _number_out_of_range(root, tmp_path):
    """A number a person types that int() reads (it strips white space, U+2028 and U+2029 among it) but the range
    refuses: argparse's error names the text as typed"""
    named = "\u2028 0 \u2029"
    return ("trend", root, "--limit", named), "err", named


def _graph_json_missing(root, tmp_path):
    named = f"gone{MARKER}.json"
    return ("visualize", root, "--source", "graph-json", "--graph-json", named), "out", named


def _written(command: str, *more: str):
    def make(root, tmp_path):
        named = str(tmp_path / f"out{MARKER}" / "o.md")
        return (command, root, *more, "--output", named), "out", named
    return make


def _not_written(root, tmp_path):
    parent = tmp_path / f"file{MARKER}"
    parent.write_text("x\n", encoding="utf-8")
    named = str(parent / "o.md")
    return ("report", root, "--output", named), "err", named


CELLS = [
    Cell("a path named on the command line", "check (path does not exist)", _missing("check")),
    Cell("a path named on the command line", "report (path does not exist)", _missing("report")),
    Cell("a path named on the command line", "trend (path does not exist)", _missing("trend")),
    Cell("a path named on the command line", "trend (not a directory)", _not_a_directory("trend")),
    Cell("a path named on the command line", "check (no project marker, no code files found under)",
         _empty_directory("check")),
    Cell("a path named on the command line", "check (cannot access path)", _refused_name("check")),
    Cell("a path named by --graph-json", "visualize (graph.json does not exist)", _graph_json_missing),
    Cell("a number a person types", "trend (must be between)", _number_out_of_range),
    Cell("a file name of the project, through the external graph's link", "sync auto (import failed)",
         _external_graph_link),
    Cell("a path named by --output", "report (report generated)", _written("report")),
    Cell("a path named by --output", "visualize (diagram generated)", _written("visualize", "--type", "dependencies")),
    Cell("a path named by --output", "report (cannot write the output file)", _not_written),
]


@pytest.mark.parametrize("cell", CELLS, ids=lambda cell: f"{cell.source} x {cell.output}")
def test_a_path_a_person_names_is_shown_escaped_once(cell, project, tmp_path, monkeypatch, capsys):
    argv, stream, named = cell.make(project, tmp_path)
    _, out, err = _run(monkeypatch, capsys, *argv)
    _for_person(out if stream == "out" else err, named)


# The rules file's line: an unknown escape (\q) after a tab and two format characters, inside a quoted scalar
MARKED_YAML = 'a: "‮​\t\\q"\n'
# A tab alone, where the YAML error names the character it found ('\t', its own words with one backslash)
TAB_YAML = "a: [x,\tb: c: d]\n"


def _carets(text: str) -> list:
    """The character each caret line points at in the line above it"""
    lines = text.split("\n")
    return [lines[i - 1][line.index("^")] for i, line in enumerate(lines)
            if i and re.fullmatch(r" *\^\)?", line) and len(lines[i - 1]) > line.index("^")]


def test_the_caret_of_a_yaml_error_points_at_its_character_after_a_tab(project, monkeypatch, capsys):
    """a rules file line of the source "a line of the rules file" x the output "check's warning": the caret stands under
    the character the error names, the quote that opens the scalar and the q of the unknown escape, though a tab, two
    format characters and a backslash before it are written as escapes. Not held (the review's L1, old and unchanged):
    after a wide character (CJK, an emoji: two terminal columns) the caret stands inside it, and after a combining mark
    (no column) one column right per mark; combining marks are a ruled exception of guard 7 (the plan, class E), and
    the column a terminal gives a character is not Headrace's to know"""
    _rules(project, MARKED_YAML)
    _, _, err = _run(monkeypatch, capsys, "check", "a.py")
    assert "‮" not in err and "\t" not in err, err
    pointed = _carets(err)
    assert pointed and pointed == ['"', "q"] * (len(pointed) // 2), (pointed, err)


def _yaml_reason(text: str) -> str:
    """The YAML error of text on one line, as the program's data holds it"""
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as error:
        return " ".join(str(error).split())
    raise AssertionError("no YAML error")


def test_check_and_rules_check_write_a_yaml_error_alike(project, monkeypatch, capsys):
    """The source "a line of the rules file" x the outputs check (text), rules check (text): the error's own words
    '\\t' are written with one backslash in both, and the error reads the same in both"""
    _rules(project, TAB_YAML)
    _, check_out, _ = _run(monkeypatch, capsys, "check", "a.py")
    _, rules_out, _ = _run(monkeypatch, capsys, "rules", "check")
    reason = _yaml_reason(TAB_YAML)
    assert "found character '\\t'" in reason
    for out in (check_out, rules_out):
        assert visible(reason) in out, out
        assert "'\\\\t'" not in out, out


def test_json_holds_the_raw_one_line_reason(project, monkeypatch, capsys):
    """The outputs check --format json and rules check --format json hold the reason as the data has it, raw, and the
    same in both"""
    _rules(project, MARKED_YAML)
    reason = _yaml_reason(MARKED_YAML)
    _, check_out, _ = _run(monkeypatch, capsys, "check", "a.py", "--format", "json")
    _, rules_out, _ = _run(monkeypatch, capsys, "rules", "check", "--format", "json")
    messages = [v["message"] for v in json.loads(check_out)["violations"] if v["type"] == "rules_file"]
    assert messages and reason in messages[0], messages
    errors = [f["message"] for f in json.loads(rules_out) if f["level"] == "error"]
    assert errors and all(reason in message for message in errors), errors


def test_a_marked_rules_file_line_is_shown_escaped_once(project, monkeypatch, capsys):
    """The source "a line of the rules file" x the outputs check (warning, finding) and rules check (text)"""
    _rules(project, MARKED_YAML)
    reason = _yaml_reason(MARKED_YAML)
    _, check_out, check_err = _run(monkeypatch, capsys, "check", "a.py")
    _, rules_out, _ = _run(monkeypatch, capsys, "rules", "check")
    for text in (check_out, rules_out):
        assert visible(reason) in text, text
        assert not [c for c in HIDDEN if c in text], text
    assert not [c for c in HIDDEN if c in check_err], check_err


# ---------- A line feed in a path a person names (ruling 2) ----------

# FORGED after the visible line feed, written with one backslash (a doubled \\\\n is an escape written twice)
ONCE_FORGED = re.compile(r"(?<!\\)\\nerror: FORGED")


def _forged_only_escaped(text: str) -> None:
    """FORGED appears only escaped, after the visible line feed: no line of text starts with it"""
    for line in text.split("\n"):
        assert line.count("FORGED") == len(ONCE_FORGED.findall(line)), text


def _missing_forms(tmp_path):
    gone = str(tmp_path / f"p{FORGED}" / "gone")
    return [("check", gone), ("report", gone), ("trend", gone), ("benchmark", gone), ("visualize", gone),
            ("init", gone), ("rules", "check", gone), ("baseline", gone), ("sync", "status", "--path", gone),
            ("sync", "export", "--path", gone), ("hooks", "status", "--path", gone),
            ("hooks", "install", "--path", gone)]


def test_a_line_feed_in_a_missing_path_never_starts_a_line(project, tmp_path, monkeypatch, capsys):
    for argv in _missing_forms(tmp_path):
        _, out, err = _run(monkeypatch, capsys, *argv)
        _forged_only_escaped(out + err)
        assert "FORGED" in out + err, argv  # the path is named


def test_a_line_feed_in_an_existing_directory_name_never_starts_a_line(tmp_path, monkeypatch, capsys):
    """An existing directory with no project marker and no code file, named with a line feed: check takes it as the
    project root and says so, and says that nothing was checked under it; neither line lets the name start a line"""
    named = tmp_path / f"empty{FORGED}"
    named.mkdir()
    monkeypatch.chdir(tmp_path)
    _, out, err = _run(monkeypatch, capsys, "check", named)
    _forged_only_escaped(out + err)
    assert "no project marker found" in err and "no code files found under" in err, err


def test_a_line_feed_in_a_project_path_never_starts_a_line(tmp_path, monkeypatch, capsys):
    """A project whose directory name holds a line feed, through the commands that run on it and name it"""
    root = tmp_path / f"p{FORGED}"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "a.py").write_text("value = 1\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    out_file = str(tmp_path / f"o{FORGED}" / "r.md")
    for argv in [("check", root), ("report", root, "--output", out_file), ("trend", root),
                 ("visualize", root, "--output", out_file), ("sync", "status", "--path", root),
                 ("hooks", "status", "--path", root), ("check", tmp_path / "empty")]:
        (tmp_path / "empty").mkdir(exist_ok=True)
        _, out, err = _run(monkeypatch, capsys, *argv)
        _forged_only_escaped(out + err)
