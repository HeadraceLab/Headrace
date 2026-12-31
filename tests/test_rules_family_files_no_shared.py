"""Step D4 of rules per language (the designer's third reply, D2 point 4; row R3-11): with family files and no
shared rules file, rules check and the server's instructions say "no shared rules file; family files: ..." instead of
"no rules file", and both say that the built-in defaults apply wherever the family files set nothing (the designer's
Part B 2: the family files' rules lie over the defaults); without family files both say main's text, byte for byte. A family file is no root marker
(tests/test_rules_family_files_entry.py::test_a_project_root_is_still_marked_by_the_shared_file_only)."""
import pytest

from headrace import Headrace, mcp_server
from headrace.cli_rules import lint_rules
from headrace.languages import family_label

MAIN_INFO = "no rules file, the built-in default rules apply (headrace init creates one)"
MAIN_SENTENCE = " against the built-in default rules (no rules file was found)."


def _project(root, **files):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("X = 1\n", encoding="utf-8")
    for name, text in files.items():
        (root / ".headrace" / f"rules.{name}.yaml").write_text(text, encoding="utf-8")
    return root


def _infos(root):
    return [f["message"] for f in lint_rules(root) if f["level"] == "info"]


@pytest.mark.parametrize("files, families", [
    ({"go": "size: {max_file_lines: 400}\n"}, ["go"]),
    ({"go": "size: {max_file_lines: 400}\n", "js": "naming: {files: kebab-case}\n"}, ["js", "go"]),
    ({"cpp": "", "go": "a: [\n"}, ["go", "cpp"]),  # every family file found, read or not, in the registry's order
])
def test_family_files_without_a_shared_file_are_named_in_place_of_no_rules_file(tmp_path, files, families):
    root = _project(tmp_path, **files)
    names = ", ".join(map(family_label, families))  # each family named to a person by the one function (R3-17)
    assert (f"no shared rules file; family files: {names}; the built-in defaults apply wherever the family files set "
            "nothing (headrace init creates one)") \
        in _infos(root) and MAIN_INFO not in _infos(root)
    text = mcp_server.server_instructions(Headrace(str(root)))
    assert MAIN_SENTENCE not in text
    # The instructions' sentence, in the plain case and the roots case (R8-7); it is sent where every other line of
    # main's form still fits (tests/test_mcp_instructions_family_sentence.py), main's words otherwise
    manager = Headrace(str(root))._config_manager
    assert mcp_server._rules_sentence(manager, "this project") == (
        f"Headrace checks this project with the family files (no shared rules file; family files: {names}); the built-in "
        "defaults apply wherever the family files set nothing.")
    assert mcp_server._rules_sentence(manager, None) == (
        f"The rules are those of the family files (no shared rules file; family files: {names}); the built-in defaults "
        "apply wherever the family files set nothing.")
    assert mcp_server._rules_sentence(manager, "this project", long=False) == (
        f"Headrace checks this project against the built-in default rules (no shared rules file; family files: {names}).")


@pytest.mark.parametrize("files", [{}, {"java": "size: {max_file_lines: 4}\n", "old": "{}\n"}],
                         ids=["no-file", "reserved-and-unknown-names-only"])
def test_without_family_files_both_say_main_s_text(tmp_path, files):
    root = _project(tmp_path, **files)
    assert MAIN_INFO in _infos(root)
    assert MAIN_SENTENCE in mcp_server.server_instructions(Headrace(str(root)))


def test_with_a_shared_file_nothing_changes(tmp_path):
    root = _project(tmp_path, go="size: {max_file_lines: 400}\n")
    (root / ".headrace" / "rules.yaml").write_text("{}\n", encoding="utf-8")
    assert not [m for m in _infos(root) if "no shared rules file" in m]
    assert "against the rules in .headrace/rules.yaml." in mcp_server.server_instructions(Headrace(str(root)))


def test_with_a_shared_file_that_cannot_be_read_both_say_the_same_true_sentence(tmp_path):
    """The lead's ruling on finding 3 of the review: family files are read when the shared file cannot be, so the
    built-in defaults apply only where they set nothing. Mutant: the unreadable case keeps main's words"""
    root = _project(tmp_path, go="size: {max_file_lines: 400}\n")
    (root / ".headrace" / "rules.yaml").write_text("layers: [unclosed\n", encoding="utf-8")
    assert "family files: go; the built-in defaults apply wherever the family files set nothing" in _infos(root)
    assert "the built-in default rules apply" not in _infos(root)
    assert mcp_server._rules_sentence(Headrace(str(root))._config_manager, "this project") == (
        "Headrace checks this project with the family files (family files: go), as the rules file .headrace/rules.yaml "
        "could not be loaded (headrace rules check tells why); the built-in defaults apply wherever the family files set "
        "nothing.")


def test_with_a_shared_file_that_cannot_be_read_and_no_family_file_both_say_main_s_words(tmp_path):
    root = _project(tmp_path)
    (root / ".headrace" / "rules.yaml").write_text("layers: [unclosed\n", encoding="utf-8")
    assert "the built-in default rules apply" in _infos(root)
    assert mcp_server.server_instructions(Headrace(str(root))).splitlines()[0].endswith(
        " against the built-in default rules: the rules file .headrace/rules.yaml could not be loaded (headrace rules "
        "check tells why).")
