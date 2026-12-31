"""A scope that leaves files out (the designer's answer 1.1 B of 2026-11-29, the lead's rulings on milestone 0 of stream
scope-empty): a source file outside the scope gets an entry in check <dir>, report and check_project exactly as an
exempt file does (risk_level not_checked) and is counted under the kind `outside the scope`, the word pre-commit
counts it with; when no file was checked the verdict says `every file is outside the scope of the rules file`; the two
untrue lines on standard error are replaced by true ones; exit codes and go_ahead stay. The projects are those of
the lead's file of facts of 2026-11-29, "The question"."""
import contextlib
import io
import json
import sys

import pytest

from conformance.entry_calls import inside, tool

KIND = "outside the scope"
REASON = "every file is outside the scope of the rules file"
NOTHING = f"⏭️ not checked: no file under . was checked, {REASON}"
UNTRUE = ("the scan found no source files", "no code files found under")


def project(root, rules):
    for rel, text in (("src/app/util.py", "def util():\n    return 1\n"),
                      ("src/app/main.py", "from app.util import util\n\n\ndef main():\n    return util()\n"),
                      ("README.md", "# readme\n")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return root


ALL_OUT = {"qall": 'scope: ["!src/**"]\n', "qnone": 'scope: ["lib/**"]\n', "qall2": 'scope: ["src/**", "!src/**"]\n',
           "qmis": 'scope: ["scr/**"]\n'}
ONE = 'scope: ["src/**", "!src/app/util.py"]\n'


def run(root, *argv):
    """(exit code, standard output, standard error) of headrace argv in root"""
    from headrace import cli as cli_module
    out, err = io.StringIO(), io.StringIO()
    saved = sys.argv
    sys.argv = ["headrace", *argv]
    try:
        with inside(root), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli_module.main()
    finally:
        sys.argv = saved
    return code, out.getvalue(), err.getvalue()


def stderr_of(root, *argv):
    """standard error with the log lines of the headrace logger, as a person sees them"""
    import logging
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    logger = logging.getLogger("headrace")
    logger.addHandler(handler)
    try:
        code, out, err = run(root, *argv)
    finally:
        logger.removeHandler(handler)
    return code, out, err + stream.getvalue()


# ---------- the count and the entries ----------

@pytest.mark.parametrize("name", sorted(ALL_OUT))
def test_check_json_counts_and_lists_every_file_left_out(tmp_path, name):
    code, out, _ = run(project(tmp_path / name, ALL_OUT[name]), "check", ".", "--format", "json")
    answer = json.loads(out)
    assert code == 0 and answer["go_ahead"] is True, out
    assert answer["summary"] == NOTHING, answer["summary"]
    assert answer["files_not_checked"] == {"total": 2, "by_kind": {KIND: 2}}, answer["files_not_checked"]
    assert answer["files_checked"] == 0 and answer["risk_level"] == "not_checked"
    assert sorted((f["file"], f["risk_level"], f["skipped_checks"]) for f in answer["files"]) == [
        ("src/app/main.py", "not_checked", ["file outside scope"]),
        ("src/app/util.py", "not_checked", ["file outside scope"])], answer["files"]


def test_check_text_and_markdown_give_the_reason_and_the_count(tmp_path):
    root = project(tmp_path / "qall", ALL_OUT["qall"])
    code, out, _ = run(root, "check", ".")
    assert code == 0 and f"Verdict: {NOTHING}" in out and f"2 files not checked ({KIND} 2)" in out, out
    code, out, _ = run(root, "check", ".", "--format", "markdown")
    assert code == 0 and NOTHING in out and f"2 files not checked ({KIND} 2)" in out, out


def test_check_sarif_counts(tmp_path):
    code, out, _ = run(project(tmp_path / "qall", ALL_OUT["qall"]), "check", ".", "--format", "sarif")
    text = json.dumps(json.loads(out), ensure_ascii=False)
    assert code == 0 and NOTHING in text and f'"by_kind": {{"{KIND}": 2}}' in text, text


def test_a_scope_that_leaves_one_file_out_counts_it(tmp_path):
    root = project(tmp_path / "qone", ONE)
    answer = json.loads(run(root, "check", ".", "--format", "json")[1])
    assert answer["summary"] == (f"✅ low risk (max 5/100): 1 checked file passes; 1 file not checked ({KIND} 1); "
                                 "0 errors, 0 warnings, 1 info"), answer["summary"]
    assert answer["files_not_checked"] == {"total": 1, "by_kind": {KIND: 1}} and answer["files_checked"] == 1
    assert [f["file"] for f in answer["files"]] == ["src/app/main.py", "src/app/util.py"], answer["files"]
    assert f"1 file not checked ({KIND} 1)" in run(root, "check", ".")[1]


def test_report_counts_as_check(tmp_path):
    root = project(tmp_path / "qall", ALL_OUT["qall"])
    summary = json.loads(run(root, "report", "--format", "json")[1])["summary"]
    assert summary["verdict"] == NOTHING and summary["files_not_checked"] == {"total": 2, "by_kind": {KIND: 2}}
    assert summary["total_files"] == 2, summary  # counted as an exempt file is (the lead's ruling on M1)
    markdown = run(root, "report")[1]
    assert "**Files**: 2" in markdown and NOTHING in markdown, markdown
    assert "<strong>Files</strong>: 2" in run(root, "report", "--format", "html")[1]
    one = json.loads(run(project(tmp_path / "qone", ONE), "report", "--format", "json")[1])["summary"]
    assert one["verdict"] == f"✅ 1 checked file passes; 1 file not checked ({KIND} 1)", one


@pytest.mark.parametrize("detail", ["summary", "full"])
def test_check_project_counts_as_check(tmp_path, detail):
    root = project(tmp_path / "qall", ALL_OUT["qall"])
    answer = tool(root, "check_project", {"path": ".", "detail": detail})
    assert answer["summary"] == NOTHING and answer["go_ahead"] is True, answer
    assert answer["files_not_checked"] == {"total": 2, "by_kind": {KIND: 2}}, answer


def test_a_subdirectory_counts_only_its_files(tmp_path):
    root = project(tmp_path / "qone", ONE)
    (root / "lib").mkdir()
    (root / "lib" / "x.py").write_text("X = 1\n", encoding="utf-8")
    answer = json.loads(run(root, "check", "lib", "--format", "json")[1])
    assert answer["summary"] == f"⏭️ not checked: no file under lib was checked, {REASON}", answer["summary"]
    assert answer["files_not_checked"] == {"total": 1, "by_kind": {KIND: 1}}


def test_a_mix_of_kinds_gives_the_kinds_with_their_numbers(tmp_path):
    rules = 'scope: ["!src/app/util.py"]\nexemptions:\n  - pattern: "src/app/main.py"\n    reason: kept\n'
    code, out, _ = run(project(tmp_path / "qmix", rules), "check", ".")
    assert code == 0 and "Verdict: ⏭️ not checked: no file under . was checked\n" in out, out
    assert f"2 files not checked (exempt 1, {KIND} 1)" in out, out


# ---------- standard error ----------

def test_the_untrue_lines_on_standard_error_are_replaced(tmp_path):
    root = project(tmp_path / "qall", ALL_OUT["qall"])
    for argv in (("check", "."), ("report",)):
        _, _, err = stderr_of(root, *argv)
        assert not any(line in err for line in UNTRUE), err
        assert ("warning: every code file under . is outside the scope of the rules file, nothing was checked "
                "(headrace rules check tells more)") in err, err
        assert ("no python source files in the scope of the rules file: it leaves out the 2 source files the scan "
                "found") in err, err


def test_a_project_without_source_files_keeps_its_lines(tmp_path):
    root = tmp_path / "qnew"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text('scope: ["src/**"]\n', encoding="utf-8")
    (root / "README.md").write_text("r\n", encoding="utf-8")
    code, out, err = stderr_of(root, "check", ".")
    assert code == 0 and "the scan found no source files" in err and \
        "warning: no code files found under ., nothing was checked" in err, err
    assert "Verdict: ⏭️ not checked: no file under . was checked\n" in out, out


# ---------- pre-commit keeps its count, in the same word ----------

def test_pre_commit_counts_in_the_same_word(tmp_path):
    from headrace.core_not_checked import not_checked_kind
    from headrace import Headrace
    root = project(tmp_path / "qone", ONE)
    with inside(root):
        result = Headrace(str(root)).check_file("src/app/util.py")
    assert not_checked_kind(result) == KIND


def test_each_language_s_scan_line_speaks_of_its_own_files(tmp_path):
    """The review's L1: with python and go named and no Go file, only Python's line counts the files left out"""
    root = project(tmp_path / "qlang", 'language: [python, go]\nscope: ["!src/**"]\n')
    _, _, err = stderr_of(root, "check", ".")
    assert ("no python source files in the scope of the rules file: it leaves out the 2 source files the scan found"
            in err), err
    assert "no go source files found under the project; the scan found no source files" in err, err
    assert "no go source files in the scope" not in err, err
