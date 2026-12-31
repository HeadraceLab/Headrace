"""The project map's line with a scope (item 3 of stream tail-5, from the second look at scope-empty): when the scope
of the rules file leaves out the project language's files and keeps another language's, the line says that the scope
leaves them out, as the line of a scope that leaves out every file does, and names what the scan covered; the line
of a project without such files keeps its words."""
import contextlib
import io
import logging
import sys

from conformance.entry_calls import inside
from headrace.project_map import scan_warnings

# the files left out are counted for the language's family, so worded without a language (the lead's ruling on L2)
LEFT_OUT = ("no python source files in the scope of the rules file: it leaves out the 2 source files the scan found; "
            "the scan covered 1 typescript file (headrace rules check tells more)")
UNTRUE = "no python source files found under the project"


def test_the_line_says_the_scope_leaves_the_files_out():
    project_map = {"languages": {"typescript": 1}}
    assert scan_warnings(project_map, "python", {"python": 2}) == [LEFT_OUT]


def test_the_lines_without_files_left_out_keep_their_words():
    project_map = {"languages": {"typescript": 1}}
    assert scan_warnings(project_map, "python", {}) == [
        "no python source files found under the project; the scan covered 1 typescript file"]
    assert scan_warnings({"languages": {}}, "python", {"python": 2}) == [
        "no python source files in the scope of the rules file: it leaves out the 2 source files the scan found "
        "(headrace rules check tells more)"]


def stderr_of(root, *argv):
    """standard error of headrace argv in root, with the log lines of the headrace logger"""
    from headrace import cli as cli_module
    out, err, stream = io.StringIO(), io.StringIO(), io.StringIO()
    handler, logger, saved = logging.StreamHandler(stream), logging.getLogger("headrace"), sys.argv
    logger.addHandler(handler)
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cli_module.main()
    finally:
        sys.argv = saved
        logger.removeHandler(handler)
    return err.getvalue() + stream.getvalue()


def test_check_and_report_say_it(tmp_path):
    root = tmp_path / "proj"
    for rel, text in (("app/a.py", "A = 1\n"), ("app/b.py", "B = 2\n"), ("web/w.ts", "export const w = 1;\n"),
                      ("pyproject.toml", "")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text('scope: ["web/**"]\n', encoding="utf-8")
    for argv in (("check", "."), ("report",)):
        err = stderr_of(root, *argv)
        assert LEFT_OUT in err and UNTRUE not in err, err


def test_both_lines_word_the_files_left_out_alike():
    """A family's count (a .ts file under JavaScript) carries no language word, with or without files covered"""
    from headrace.languages import language_family
    family = {language_family("javascript"): 1}
    alone = scan_warnings({"languages": {}}, "javascript", family)[0]
    covered = scan_warnings({"languages": {"python": 1}}, "javascript", family)[0]
    for line in (alone, covered):
        assert "it leaves out the 1 source file the scan found" in line and "javascript source file the" not in line

