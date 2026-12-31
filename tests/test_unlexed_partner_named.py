"""A Python file whose code the one lexer cannot read is named by the duplicate body check of every file that is
compared with it (design K13, line L1; the look, k13l1-5; the lead's items 4 and 19: "every road whose check's ANSWER
can differ because the text was not lexed hands that cut to the collector of the check in hand").

The project: src/p/a.py and src/p/b.py hold one body but for the words of a one-line string, which the hash leaves out,
so the two are the same body; src/p/b.py also holds an f-string in the field of another, on a line of its own. Where the
lexer reads no such nesting (its row's limit lowered to one through the module's own question), the body of src/p/b.py
is hashed with the words of its strings as code, the pair is not found, and the scan entry of src/p/b.py keeps the cut:
the result of src/p/a.py names it, once, on every road. Every interpreter of the matrix parses both files.
"""
import json
import os
import sys
import time

import pytest

from headrace import Headrace, python_syntax

BODY = ("def {name}(rows, limit):\n    kept = []\n    total = 0\n    for row in rows:\n        if row.size > limit:\n"
        "            kept.append(row.name)\n            total += row.size\n    log(\"{words}\", total)\n"
        "    return kept, total\n")
FIRST = BODY.format(name="first", words="the first words")
FILES = {"pyproject.toml": "[project]\nname = \"p\"\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
         "src/p/a.py": FIRST,
         "src/p/b.py": "SHOWN = f\"{f'{1}'}\"\n\n\n" + BODY.format(name="second", words="some other words"),
         "src/p/c.py": "VALUE = 1\n"}
LINE = "src/p/b.py: an f-string or t-string at line 1 is nested more than"


@pytest.fixture
def root(tmp_path):
    for rel, text in FILES.items():
        path = tmp_path / "p" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        os.utime(path, (time.time() - 3600, time.time() - 3600))  # older than the racy window: the caches keep it
    return tmp_path / "p"


@pytest.fixture
def unlexed(monkeypatch):
    """The lexer reads no f-string in the field of another; the reading it keeps is forgotten before and after"""
    python_syntax.lex.cache_clear()
    monkeypatch.setattr(python_syntax, "limit", lambda row: 1)
    yield monkeypatch
    python_syntax.lex.cache_clear()


def _named(notes):
    return [note for note in notes if note.startswith(LINE)]


def _records(skips):
    """(file, checks) of the records of cuts, as the API or an answer gives them"""
    given = [record if isinstance(record, dict) else record._asdict() for record in skips]
    return [(record["file"], tuple(record["checks"])) for record in given]


OF_B = [("src/p/b.py", ("duplicate_content",))]


def _bodies(violations):
    return [v for v in violations if (v["type"] if isinstance(v, dict) else v.type) == "duplicate_content"]


def _check(root, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *args, "--format", "json"])
    main()
    return json.loads(capsys.readouterr().out)


def _tool(name):
    from headrace.tools import get_all_tools
    return next(tool for tool in get_all_tools() if tool.get_name() == name)


def test_the_two_bodies_are_one_and_no_cut_is_named_where_the_lexer_reads_both(root):
    """The control: without the cut the pair is found, and nothing is said"""
    result = Headrace(str(root)).check_file("src/p/a.py")
    assert len(_bodies(result.violations)) == 1 and _named(result.skipped_checks) == [] and result.skips == []


def test_a_single_file_s_check_names_the_cut_of_the_file_it_is_compared_with(root, unlexed):
    result = Headrace(str(root)).check_file("src/p/a.py")
    assert _bodies(result.violations) == []
    assert len(_named(result.skipped_checks)) == 1 and _records(result.skips) == OF_B


def test_the_file_s_own_check_names_its_cut_once(root, unlexed):
    """The scan entry's record and the one its own check makes are one"""
    result = Headrace(str(root)).check_file("src/p/b.py")
    assert len(_named(result.skipped_checks)) == 1 and _records(result.skips) == OF_B


def test_a_file_with_no_function_to_compare_names_nothing(root, unlexed):
    """The twin: src/p/c.py is compared with no body, so its answer cannot differ"""
    result = Headrace(str(root)).check_file("src/p/c.py")
    assert _named(result.skipped_checks) == [] and result.skips == []


def test_new_code_for_the_file_is_not_compared_with_its_old_content(root, unlexed):
    """The content on disk of the file being checked is no partner: new code the lexer reads names no cut of it"""
    result = Headrace(str(root)).check_new_code("src/p/b.py", FIRST)
    assert _named(result.skipped_checks) == [] and result.skips == []


def test_a_warm_scan_names_it_too(root, unlexed):
    """The entry keeps the cut: once the lexer reads the file again, only the caches of the scan can give it"""
    Headrace(str(root)).check_file("src/p/a.py")
    unlexed.undo()
    python_syntax.lex.cache_clear()
    result = Headrace(str(root)).check_file("src/p/a.py")
    assert len(_named(result.skipped_checks)) == 1 and _records(result.skips) == OF_B


def test_the_command_line_names_it_in_each_result_it_leaves_short(root, unlexed, capsys):
    answer = _check(root, unlexed, capsys, "src/p/a.py")
    assert len(_named(answer["skipped_checks"])) == 1 and _records(answer["skips"]) == OF_B
    entries = {entry["file"]: entry for entry in _check(root, unlexed, capsys, ".")["files"]}
    assert {name: len(_named(entry["skipped_checks"])) for name, entry in entries.items() if name.startswith("src/")} \
        == {"src/p/a.py": 1, "src/p/b.py": 1, "src/p/c.py": 0}
    assert _records(entries["src/p/a.py"]["skips"]) == _records(entries["src/p/b.py"]["skips"]) == OF_B


@pytest.mark.parametrize("tool,arguments", [("check_file", {"file_path": "src/p/a.py"}),
                                            ("check_new_code", {"file_path": "src/p/a.py", "code": FIRST}),
                                            ("pre_flight_check", {"file_path": "src/p/a.py", "code": FIRST})])
def test_the_mcp_tools_name_it(root, unlexed, tool, arguments):
    answer = _tool(tool).execute_tool(Headrace(str(root)), arguments)
    assert len(_named(answer["skipped_checks"])) == 1 and _records(answer["skips"]) == OF_B


def test_check_project_gives_the_record_once_at_its_top(root, unlexed):
    """The MCP tool's own placement: the record of another file stands once, at the top; each entry says how many of
    its result's records stand there, and the file the record is of lists it as its own"""
    answer = _tool("check_project").execute_tool(Headrace(str(root)), {"detail": "full"})
    assert len(_named(answer["skipped_checks"])) == 1 and _records(answer["skips"]) == OF_B
    entries = {entry["file"]: entry for entry in answer["files"]}
    first, second = entries["src/p/a.py"], entries["src/p/b.py"]
    assert _named(first["skipped_checks"]) == [] and first["skips"] == [] and first["skips_at_top_count"] == 1
    assert len(_named(second["skipped_checks"])) == 1 and _records(second["skips"]) == OF_B


def test_a_file_exempt_from_the_check_names_nothing(root, unlexed):
    (root / ".headrace" / "rules.yaml").write_text(
        FILES[".headrace/rules.yaml"] + "exemptions:\n  - pattern: src/p/a.py\n    reason: x\n"
        "    checks: [duplicate_content]\n", encoding="utf-8")
    result = Headrace(str(root)).check_file("src/p/a.py")
    assert _named(result.skipped_checks) == [] and result.skips == []


def _content_cuts(records):
    return [record for record in _records(records) if record[1] == ("duplicate_content",)]


def test_the_notes_before_a_write_name_what_the_check_of_the_same_content_names(root, unlexed):
    """The list (Headrace.skipped_checks) is that of a check it makes, from a fresh object too, so it names the cut of the
    compared file as the check of the same content does"""
    checked = Headrace(str(root)).check_new_code("src/p/a.py", FIRST)
    notes, cuts = Headrace(str(root))._skipped_checks_and_skips("src/p/a.py", FIRST)
    assert notes == checked.skipped_checks and len(_named(notes)) == 1
    assert _records(cuts) == _records(checked.skips) == OF_B


@pytest.mark.parametrize("path,code", [("src/p/c.py", "VALUE = 1\n"), ("src/p/b.py", FIRST)])
def test_the_notes_before_a_write_name_no_cut_the_check_does_not(root, unlexed, path, code):
    """The twins: content with no body to compare, and the file's own old content"""
    checked = Headrace(str(root)).check_new_code(path, code)
    notes, cuts = Headrace(str(root))._skipped_checks_and_skips(path, code)
    assert notes == checked.skipped_checks and _named(notes) == [] and cuts == []


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
@pytest.mark.parametrize("code", [FIRST, "def go():\n    return 1\n"], ids=["a body to compare", "none"])
def test_the_notes_before_a_write_name_the_cuts_the_scan_recorded(root, tmp_path, code):
    """k13l1c-x1: the list is that of a check, which reads the scan, so it has what the scan recorded as leaving the
    dependency edges short and hands to every check (budgets.travels_with_the_map), here a source file that is a link
    leading outside the project"""
    (tmp_path / "outside.py").write_text("x = 1\n", encoding="utf-8")
    (root / "core").mkdir()
    (root / "core" / "away.py").symlink_to(tmp_path / "outside.py")
    checked = Headrace(str(root)).check_new_code("src/p/a.py", code)
    notes, cuts = Headrace(str(root))._skipped_checks_and_skips("src/p/a.py", code)
    assert len([note for note in notes if "core/away.py" in note]) == 1, notes
    assert notes == checked.skipped_checks and cuts == checked.skips
    assert [(cut.cause, cut.source) for cut in cuts] == [("not_read", "core/away.py")]


def test_the_notes_before_a_write_name_a_configuration_file_the_scan_did_not_use(root):
    """k13l1d-1: another record that leaves the dependency edges short: a tsconfig.json over the size cap, read for the project's one .ts file"""
    (root / "src" / "web.ts").write_text("export const a = 1;\n", encoding="utf-8")
    (root / "tsconfig.json").write_text("{" + " " * (1 << 20) + "}\n", encoding="utf-8")
    checked = Headrace(str(root), language="python").check_new_code("src/p/a.py", FIRST)
    notes, cuts = Headrace(str(root), language="python")._skipped_checks_and_skips("src/p/a.py", FIRST)
    assert len([note for note in notes if "tsconfig.json" in note]) == 1, notes
    assert notes == checked.skipped_checks and cuts == checked.skips
    assert [(cut.cause, cut.source) for cut in cuts] == [("not_read", "tsconfig.json")]


COUNTED = "dependency edges and the dependency cycles found on them: "


def _links(root, tmp_path, count):
    """count source files that are links leading outside the project: each a cut the scan records"""
    (tmp_path / "outside.py").write_text("x = 1\n", encoding="utf-8")
    (root / "core").mkdir()
    for number in range(count):
        (root / "core" / f"away{number}.py").symlink_to(tmp_path / "outside.py")


def _of_the_edges(notes):
    """(the notes of one link, the notes that count cuts)"""
    return [n for n in notes if "core/away" in n and COUNTED not in n], [n for n in notes if COUNTED in n]


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
@pytest.mark.parametrize("links,counted", [(1, 0), (2, 1)])
def test_the_note_of_the_edges_before_a_write_in_a_project_without_rust(root, tmp_path, links, counted):
    """k13l1g-3: the code adds an import, so the check's cycle step runs and gives the note of the edges: of one cut that
    cut's own line; of two a note that counts them, beside each cut's own line. The list is the check's, so it has both"""
    _links(root, tmp_path, links)
    code = "import src.p.c\n" + FIRST
    checked = _of_the_edges(Headrace(str(root)).check_new_code("src/p/a.py", code).skipped_checks)
    before = _of_the_edges(Headrace(str(root)).skipped_checks("src/p/a.py", code))
    assert (len(checked[0]), len(checked[1])) == (links, counted), checked
    assert before == checked, before


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need a privilege on Windows")
def test_the_note_of_the_edges_before_a_write_of_content_the_scan_cannot_read(root, tmp_path, monkeypatch):
    """The other half: content the scan cannot read"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._extract_symbols

    def refusing(self, info, content):
        if "REFUSED" in content:
            raise ValueError("refused by the test")
        return original(self, info, content)
    monkeypatch.setattr(ProjectScanner, "_extract_symbols", refusing)
    _links(root, tmp_path, 2)
    code = FIRST + "\n\nREFUSED = 1\n"
    checked = _of_the_edges(Headrace(str(root)).check_new_code("src/p/a.py", code).skipped_checks)
    before = _of_the_edges(Headrace(str(root)).skipped_checks("src/p/a.py", code))
    assert before == checked and (len(before[0]), len(before[1])) == (2, 1), (before, checked)


def test_safe_write_names_the_cut_once_in_each_of_its_lists(root, unlexed):
    answer = _tool("safe_write").execute_tool(Headrace(str(root)), {"file_path": "src/p/a.py", "content": FIRST})
    assert answer["action"] == "written", answer
    for part in (answer, answer["check"]):
        assert len(_named(part["skipped_checks"])) == 1 and _content_cuts(part["skips"]) == OF_B
