"""The documents on the baseline runner, scripts/baseline_rerun.py: the entry at the top of docs/TESTING.md, and its
section "A full rerun on a fresh machine", whose table of flags is the runner's `--help`, flag for flag and word for
word, and whose quotation is the text of the script's own head; the runner's entry in the CHANGELOG's [Unreleased]
section (its flags, its default number of reruns, and its recorded exceptions as the rules file holds them); and its
line in the GUIDE's project layout.

The runner is loaded by path, as tests/test_baseline_rerun.py loads it. Its argument parser is taken at the moment it
would read the command line; one test runs its `main` with the functions that start a process or read the machine
replaced, to see which node ids the reruns are given. No pytest process starts here.

Not held here: that the runner does what its help says (tests/test_baseline_rerun.py holds its parsing, its verdict
rules, its preflight checks and its report to fixtures), and the sentences of the section outside the table, the
quotation and the sentences named below."""
import argparse
import ast
import importlib.util
import io
import re
import sys
import tempfile
import tokenize
from pathlib import Path

import pytest

from test_self_size import NUMBER_WORDS, recorded_exceptions

import _changelog

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "baseline_rerun.py"
TESTING = ROOT / "docs" / "TESTING.md"
CHANGELOG = ROOT / "docs" / "CHANGELOG.md"
README = ROOT / "docs/GUIDE.md"
HEADING = "## A full rerun on a fresh machine"
ENTRY = ("For a full rerun on a fresh machine, with the failures grouped by file and the timing tests that failed rerun "
         "alone, run `python3 scripts/baseline_rerun.py --report`; the runner's flags are listed under \"A full rerun on a fresh "
         "machine\" below.")
ROW = re.compile(r"\| `(--[a-z-]+(?: [A-Z_]+)?)` \| (.+) \|")
FLAG = re.compile(r"(?<![\w-])--[a-z][a-z-]*")
WORK_DEFAULT = ("Without `--work`, the runner writes everything to the directory `{name}` in the system's temporary "
                "directory (Python's `tempfile.gettempdir()`).")
NUMBERED = re.compile(r"\brunbook\b|\bsteps? \d|\bsections? \d", re.I)


class _Taken(Exception):
    """Carries the runner's argument parser out of main() before a single argument is read"""


def _runner():
    name = "baseline_rerun_for_the_document"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, SCRIPT)
        sys.modules[name] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sys.modules[name])
    return sys.modules[name]


def _parser(monkeypatch) -> argparse.ArgumentParser:
    """The runner's argument parser, as main() builds it"""
    def taken(self, args=None, namespace=None):
        raise _Taken(self)

    with monkeypatch.context() as patched:
        patched.setattr(argparse.ArgumentParser, "parse_args", taken)
        with pytest.raises(_Taken) as caught:
            _runner().main([])
    return caught.value.args[0]


def _help(monkeypatch) -> str:
    """What `scripts/baseline_rerun.py --help` prints, its whitespace reduced to single blanks"""
    monkeypatch.setenv("COLUMNS", "400")  # no flag's help is cut into lines in the middle of a word
    return " ".join(_parser(monkeypatch).format_help().split())


def _default(monkeypatch, dest: str):
    """The default the runner's parser gives the flag that sets `dest`"""
    (action,) = [action for action in _parser(monkeypatch)._actions if action.dest == dest]
    return action.default


def _section() -> str:
    text = TESTING.read_text(encoding="utf-8")
    assert text.count(HEADING + "\n") == 1, "docs/TESTING.md has no section " + HEADING
    rest = text.split(HEADING + "\n", 1)[1]
    return rest.split("\n## ", 1)[0]


def test_the_entry_at_the_top_names_the_command_and_links_nothing_outside_the_repository():
    text = TESTING.read_text(encoding="utf-8")
    assert ENTRY in text[:text.index("## Everyday runs")].splitlines()
    assert "../RR/" not in text and "FULL-SUITE-BASELINE" not in text


def test_the_table_of_flags_is_the_help_of_the_runner(monkeypatch):
    printed = _help(monkeypatch)
    rows = ROW.findall(_section())
    assert rows, "the section holds no table of flags"
    for flag, says in rows:
        assert f" {flag} {says} " in printed + " ", (flag, says)
    named = [flag.split()[0] for flag, _ in rows]
    assert len(named) == len(set(named)), named
    assert set(named) == set(FLAG.findall(printed)) - {"--help"}


def test_the_quotation_is_the_text_of_the_head_of_the_script():
    blocks = re.findall(r"```text\n(.*?)```", _section(), re.S)
    assert len(blocks) == 1, "the section quotes the head of the script in one block"
    head = " ".join(_runner().__doc__.split())
    paragraphs = [" ".join(paragraph.split()) for paragraph in blocks[0].split("\n\n")]
    assert paragraphs and all(paragraphs), paragraphs
    for paragraph in paragraphs:
        assert paragraph in head, paragraph
    quoted = " ".join(paragraphs)
    assert "- the reruns:" in quoted and "- the report (--report)" in quoted  # what the help names


def test_the_reruns_take_the_timing_tests_that_failed_and_no_other(tmp_path, monkeypatch):
    # What "the timing tests that failed rerun alone" says of the runner, for the command of the entry at the top of
    # docs/TESTING.md and of the CHANGELOG: main is run with its process-starting and machine-reading steps replaced
    runner = _runner()
    repo, work = tmp_path / "repo", tmp_path / "work"
    repo.mkdir()
    timed = ["tests/test_a.py::test_slow_and_failed", "tests/test_a.py::test_slow_and_passed"]
    given = []

    def run_pytest(repo, work, log, python, subset=None):
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text("FAILED tests/test_a.py::test_slow_and_failed - AssertionError: took 2.5s, at most 1.0s\n"
                       "FAILED tests/test_a.py::test_plain - assert 1 == 2\n"
                       "=========== 2 failed, 3 passed in 4.00s ===========\n", encoding="utf-8")
        return 1

    monkeypatch.setattr(runner, "_preflight", lambda *args, **kwargs: [])
    monkeypatch.setattr(runner, "_run_pytest", run_pytest)
    monkeypatch.setattr(runner, "_run_timing_list", lambda repo, work, python: list(timed))
    monkeypatch.setattr(runner, "_run_reruns", lambda repo, work, python, node_ids, *args, **kwargs:
                        given.append(list(node_ids)) or [])
    monkeypatch.setattr(runner, "_write_json", lambda context: work / "logs" / "baseline.json")
    assert runner.main(["--repo", str(repo), "--work", str(work)]) == 0
    assert given == [["tests/test_a.py::test_slow_and_failed"]]
    assert ENTRY in TESTING.read_text(encoding="utf-8").splitlines()
    assert "the timing tests that failed rerun alone" in ENTRY


def _added_entries() -> list:
    """The entries of the CHANGELOG's Added subsections of [Unreleased] and [0.1.3] (every one above [0.1.2]: a later
    stream's [Unreleased] may hold its own subsections first), their whitespace reduced to single blanks"""
    return [" ".join(item[2:].split()) for item in _changelog.entries(_changelog.since("internal 0.1.2", "Added"))]


def test_the_changelog_announces_the_runner_with_its_recorded_exceptions(monkeypatch):
    entries = [entry for entry in _added_entries() if "`scripts/baseline_rerun.py`" in entry]
    assert len(entries) == 1, "the CHANGELOG's [Unreleased] Added holds one entry for the runner"
    entry = entries[0]
    assert entry.startswith("The full-suite baseline runner: `scripts/baseline_rerun.py` runs the whole test suite "
                            "once into a log"), entry
    # its flags are the runner's, and its default number of reruns is the parser's
    named = FLAG.findall(entry)
    assert named and set(named) <= set(FLAG.findall(_help(monkeypatch))), named
    assert f"({NUMBER_WORDS[_default(monkeypatch, 'runs')]} times by default)" in entry
    assert f'docs/TESTING.md, "{HEADING[3:]}", lists its flags' in entry
    # the exceptions, their limits and their review date are the rules file's
    records = [item for item in recorded_exceptions() if item["pattern"] == "scripts/baseline_rerun.py"]
    assert len(records) == 1, ("the CHANGELOG's entry \"The full-suite baseline runner\" ([Unreleased], Added) names "
                               "the exceptions of `scripts/baseline_rerun.py`, and the rules file records "
                               f"{len(records)} entries for it: change the entry, and this test, with the record")
    record = records[0]
    parts = []
    if "max_file_lines" in record:
        parts.append(f"E-1 for its lines (at most {record['max_file_lines']:,})")
    if "max_function_lines" in record:
        parts.append(f"E-2 for its functions (at most {record['max_function_lines']} lines each)")
    count = f"{NUMBER_WORDS[len(parts)]} exception{'' if len(parts) == 1 else 's'}"
    assert (f"kept whole as one command-line program under {count} to the size limits recorded in the `overrides` of "
            f"the repository's rules file: {' and '.join(parts)}, to be reviewed by "
            f"{record['reason'].rsplit(' ', 1)[1]}.") in entry, entry
    assert ("`tests/test_baseline_rerun.py` holds the reading of a log, the verdicts of the reruns, the preflight "
            "checks and the report to fixtures; it does not run this repository's suite through the runner, nor the "
            "reruns as processes.") in entry


def test_the_project_layout_names_the_runner():
    layout = re.search(r"^## Project layout\n+```\n(.*?)```", README.read_text(encoding="utf-8"), re.S | re.M)
    assert layout, "GUIDE has no code block under \"Project layout\""
    lines = [line for line in layout.group(1).splitlines() if "baseline_rerun" in line]
    assert lines == ["├── scripts/baseline_rerun.py  # The full-suite baseline runner (docs/TESTING.md, \""
                     + HEADING[3:] + "\")"], lines
    assert SCRIPT.is_file() and _section()


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_the_section_says_where_the_runner_writes_without_work(monkeypatch):
    default = _default(monkeypatch, "work")
    assert default == Path(tempfile.gettempdir()) / default.name, default
    assert WORK_DEFAULT.format(name=default.name) in _flat(_section())


def _strings_of(tree: ast.Module, function: str) -> list:
    """The string constants of a function of the runner, its docstring left out: what it prints or writes"""
    (node,) = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == function]
    body = node.body[1:] if ast.get_docstring(node) is not None else node.body
    return [constant.value for statement in body for constant in ast.walk(statement)
            if isinstance(constant, ast.Constant) and isinstance(constant.value, str)]


def test_the_runner_names_no_document_and_no_runbook_the_repository_lacks(monkeypatch):
    # The designer's answer of 2026-12-05 (3): "A public repository must not name a document it does not have." The
    # runner's help, its head, the messages of its preflight and the report it writes say what a step does, not the
    # number of a step or a section of a working document outside the repository; the document says nothing of one
    source = SCRIPT.read_text(encoding="utf-8")
    named = re.findall(r"docs/[\w.-]+\.md", source)
    assert all(ROOT.joinpath(name).is_file() for name in named), named
    tree = ast.parse(source)
    texts = [_flat(node.value) for node in ast.walk(tree)
             if isinstance(node, ast.Constant) and isinstance(node.value, str)]
    texts += [token.string for token in tokenize.generate_tokens(io.StringIO(source).readline)
              if token.type == tokenize.COMMENT]
    assert not [text for text in texts if NUMBERED.search(text)], [text for text in texts if NUMBERED.search(text)]
    assert not NUMBERED.search(_help(monkeypatch)), _help(monkeypatch)
    assert not NUMBERED.search(_section())
