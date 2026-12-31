"""The project directory in the MCP instructions is quoted as a value is, its ' doubled (the designer's answer to
question 4 of 2026-12-17: "(a), quote it, with `'` doubled"; "The directory is the repository's word; the sentence
around it is mine"; "Apply the same transformation order as question 2 so the `"`→`'` and `'`→`''` rules agree between
the directory and the rules path"). The directory is no value of the rules file, but it stands beside one: without
quotes of its own, a ' in its name left the quotes of the first line unpaired.

It counts at the fixed width inside the budget as before, and its two quotes with it (his criterion 5 of 2026-12-06:
"Never longer than 1,500 characters as sent, the path counted at its fixed width"): a quote of the name, written
twice, counts twice inside the width, so a name with quotes in it is shown shorter and the text is never longer than
the budget as sent."""
import sys

import pytest

from _instructions_values import VALUE, read
from headrace import Headrace, mcp_sections, mcp_server


def _project(root, rules="layers: []\n"):
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".headrace").mkdir(exist_ok=True)
    (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


def _shown(root):
    return mcp_sections.at_width(mcp_sections.path_shown(str(root)))


MANY_LAYERS = "layers:\n" + "".join(f"  - name: layer{n}\n    pattern: src/l{n}/**\n" for n in range(30))


def test_the_directory_is_quoted_in_the_first_sentence(tmp_path):
    root = _project(tmp_path / "p")
    first = mcp_server.server_instructions(Headrace(str(root))).split("\n")[0]
    # the rules file at Headrace's default place is its own fixed name, bare (the designer's answer 5 of 2026-12-18)
    assert first == f"Headrace checks this project ('{_shown(root)}') against the rules in .headrace/rules.yaml."


def test_the_directory_is_quoted_in_the_first_sentence_of_a_roots_session(tmp_path):
    root = _project(tmp_path / "p")
    first = mcp_server.server_instructions(Headrace(str(root)), True).split("\n")[0]
    assert first.endswith(f"the rules below were read in '{_shown(root)}', the directory the server was started in.")


def test_the_directory_is_quoted_in_the_one_line_of_a_summary_that_cannot_be_made(tmp_path, monkeypatch):
    root = _project(tmp_path / "p")
    guard = Headrace(str(root))

    def failing(*args, **kwargs):
        raise RuntimeError("no summary")
    monkeypatch.setattr(mcp_server, "_instruction_lines", failing)
    text = mcp_server.server_instructions(guard)
    assert text.startswith(f"The rules of this project ('{_shown(root)}') could not be read for this summary; "), text


@pytest.mark.skipif(sys.platform == "win32", reason="the directory's name is made for a POSIX file system")
@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_a_quote_in_the_directory_s_name_is_doubled_and_the_quotes_of_the_line_pair(tmp_path, roots):
    root = _project(tmp_path / "a'b")
    first = mcp_server.server_instructions(Headrace(str(root)), roots).split("\n")[0]
    held, outside = read(first)
    assert "'" not in outside, first
    assert mcp_sections.unquoted(held[0]).endswith("a'b") and "a''b'" in first
    assert outside.count(VALUE) == 1  # the directory; the rules file at the default place is bare


@pytest.mark.parametrize("name", ["'" * 200, "it's" * 60, "plain" * 60, "a'", "'"])
def test_a_quote_of_the_name_counts_twice_inside_the_width(monkeypatch, name):
    """The directory as written is never longer than the width and its two quotes, whatever its name holds; a name
    that fits with its quotes doubled is written whole"""
    path = "/q/" + name
    monkeypatch.setattr(mcp_sections, "path_shown", lambda _: path)
    written = mcp_sections._directory("anywhere")
    assert len(written) <= mcp_sections.PATH_WIDTH + 2, (len(written), written)
    inside = mcp_sections.unquoted(written)
    assert path.endswith(inside.removeprefix("...")), (inside, path)
    if len(path) + path.count("'") <= mcp_sections.PATH_WIDTH:
        assert inside == path


@pytest.mark.parametrize("roots", [False, True], ids=["plain", "roots"])
def test_a_directory_full_of_quotes_never_makes_the_text_longer_than_the_budget(tmp_path, monkeypatch, roots):
    """Criterion 5, as sent: the text of a project that fills the budget, under a directory whose name is quotes"""
    guard = Headrace(str(_project(tmp_path / "p", MANY_LAYERS)))
    for path in ("/q/" + "'" * 300, "/" + "'" * 79, "/q/" + "it's" * 100):
        monkeypatch.setattr(mcp_sections, "path_shown", lambda _, text=path: text)
        text = mcp_server.server_instructions(guard, roots)
        assert len(text) <= mcp_server.INSTRUCTIONS_MAX_CHARS, (len(text), path)
        assert "'" not in read(text.split("\n")[0])[1]


def test_the_same_rules_give_the_same_sentences_wherever_the_project_lies(tmp_path, monkeypatch):
    """Criterion 6, with the quotes: a short directory, one of the width, a long one and one full of quotes give the
    same text after the first line"""
    guard, texts = Headrace(str(_project(tmp_path / "p", MANY_LAYERS))), set()
    for path in ("/zq", "/" + "x" * (mcp_sections.PATH_WIDTH - 1), "/home/" + "/".join(["a-directory"] * 30),
                 "/q/" + "'" * 200):
        monkeypatch.setattr(mcp_sections, "path_shown", lambda _, text=path: text)
        first, rest = mcp_server.server_instructions(guard).split("\n", 1)
        assert first.startswith("Headrace checks this project ('"), first
        texts.add(rest)
    assert len(texts) == 1
