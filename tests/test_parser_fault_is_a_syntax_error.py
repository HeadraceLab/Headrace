"""Text that Python's own parser cannot read is that file's parse error, also where the parser of Python 3.11 fails
while it words the error.

`s = f\"\"\"{` / `import os` / `}\"\"\"` is refused by every interpreter. Python 3.11's parser raises SystemError ("Negative
size passed to PyUnicode_New") in place of the SyntaxError it was making, which no reader of the parse expects: the
command ended with "internal error", and `check .` gave no file its result. Every call of ast.parse on the text of a
project stands in utils.ParserFaults, the one place that says such a SystemError is a syntax error.

The tests of the text itself hold on every interpreter and are red without the mend on 3.11 only; the tests that make
the parser fail (faulty) are red without it on every one.
"""
import ast
import json
import sys

import pytest

from headrace import Headrace, utils
from headrace.checkers.base import parse_python

REFUSED = 's = f"""{\nimport os\n}"""\n'
SOUND = 's = f"""{\n    1\n}"""\n'
FILES = {"pyproject.toml": "[project]\nname = \"p\"\n", ".headrace/rules.yaml": "test_presence:\n  enabled: false\n",
         "src/p/broken.py": REFUSED, "src/p/plain.py": "def f(:\n", "src/p/sound.py": SOUND}
BIG_STACK = [False, True]


@pytest.fixture
def root(tmp_path):
    for rel, text in FILES.items():
        path = tmp_path / "p" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path / "p"


@pytest.fixture
def faulty(monkeypatch):
    """ast.parse fails as Python 3.11's parser does for a text that holds "import os" in a field"""
    parse = ast.parse

    def failing(source, *args, **kwargs):
        if "{\nimport os" in source:
            raise SystemError("Negative size passed to PyUnicode_New")
        return parse(source, *args, **kwargs)
    monkeypatch.setattr(ast, "parse", failing)
    return monkeypatch


def _check(root, monkeypatch, capsys, target):
    from headrace.cli import main
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", target, "--format", "json"])
    code = main()
    out, err = capsys.readouterr()
    assert "internal error" not in out + err, err
    return code, json.loads(out)


def _kinds(entry):
    return [violation["type"] for violation in entry["violations"]]


# ---------- the text itself, on every interpreter ----------

def test_the_file_s_check_gives_its_parse_error_as_for_any_syntax_error(root, monkeypatch, capsys):
    plain, _ = _check(root, monkeypatch, capsys, "src/p/plain.py")
    code, answer = _check(root, monkeypatch, capsys, "src/p/broken.py")
    assert code == plain == 1
    assert _kinds(answer) == ["parse_error"] and answer["go_ahead"] is False


def test_the_other_files_of_a_directory_get_their_results(root, monkeypatch, capsys):
    code, answer = _check(root, monkeypatch, capsys, ".")
    entries = {entry["file"]: entry for entry in answer["files"]}
    found = [(violation["file"], violation["type"]) for violation in answer["violations"]]
    assert code == 1 and sorted(found) == [("src/p/broken.py", "parse_error"), ("src/p/plain.py", "parse_error")]
    assert entries["src/p/broken.py"]["go_ahead"] is False and entries["src/p/sound.py"]["go_ahead"] is True


def test_the_mcp_tool_answers_with_the_parse_error(root):
    from headrace.tools import get_all_tools
    tool = next(tool for tool in get_all_tools() if tool.get_name() == "check_file")
    answer = tool.execute_tool(Headrace(str(root)), {"file_path": "src/p/broken.py"})
    assert _kinds(answer) == ["parse_error"] and answer["go_ahead"] is False


def test_a_sound_f_string_over_lines_has_no_parse_error(root, monkeypatch, capsys):
    """The twin: the same string with an expression in its field, in a project of its own"""
    (root / "src" / "p" / "broken.py").unlink()
    code, answer = _check(root, monkeypatch, capsys, "src/p/sound.py")
    assert code == 0 and _kinds(answer) == []


# ---------- the parser made to fail, on every interpreter ----------

@pytest.mark.parametrize("big_stack", BIG_STACK)
def test_the_one_entry_of_the_parse_raises_a_syntax_error(faulty, big_stack):
    """On the parse of the caller's thread and on the large-stack thread's (Python 3.10's road)"""
    faulty.setattr(utils, "_NEEDS_BIG_STACK", big_stack)
    with pytest.raises(SyntaxError, match="Negative size") as caught:
        utils.parse_python_ast(REFUSED)
    assert isinstance(caught.value.__cause__, SystemError)
    tree, error = parse_python(REFUSED, "src/p/broken.py")
    assert tree is None and error.type == "parse_error" and "invalid syntax" in error.message


def test_the_scan_records_a_syntax_error(root, faulty):
    entries = {entry["path"]: entry for entry in Headrace(str(root)).project_map["files"]}
    assert entries["src/p/broken.py"]["parse_error"].startswith("SyntaxError: ")


def test_a_string_annotation_the_parser_fails_on_is_ignored_as_one_that_does_not_parse(faulty):
    """The second road to the parser: unused_imports reads the text of a string annotation as an expression"""
    from headrace.checkers.unused_imports import _string_annotation_names
    annotation = ast.Constant(value=REFUSED[4:])
    assert list(_string_annotation_names(annotation)) == []
    assert list(_string_annotation_names(ast.Constant(value="Path"))) == ["Path"]


def test_only_the_parser_s_own_fault_is_a_syntax_error():
    """An error of another kind passes as it is, and so does a SyntaxError"""
    for error in (ValueError("x"), MemoryError("x"), SyntaxError("x")):
        with pytest.raises(type(error)) as caught:
            with utils.ParserFaults():
                raise error
        assert caught.value is error
