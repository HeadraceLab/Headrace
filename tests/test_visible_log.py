"""Log lines of Headrace with names taken from the project (CTRL, second step, 2026-11-17): the handler of the headrace
logger writes every record through headrace.visible, so a control character is shown as a visible escape and a warning
stays on its line; a record whose line breaks are Headrace's own (the two parse warnings, whose YAML reason shows the
offending line and a caret) keeps them, each line written through visible on its own. record.msg stays raw."""
import logging
import sys

import pytest

from headrace import cli, log, tree_sitter_parser, ts_worker

ESC = "\x1b"
YAML_REASON = ('(mapping values are not allowed here\n  in "<unicode string>", line 1, column 5:\n    a: b: c\n'
               '        ^)\n')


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
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "ok.py").write_text("value = 1\n", encoding="utf-8")
    (tmp_path / ".headrace").mkdir()
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _run(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def _clean(text: str) -> None:
    assert ESC not in text
    assert not [line for line in text.splitlines() if line.startswith("FAKE")], text


def _rules(root, text: str) -> None:
    (root / ".headrace" / "rules.yaml").write_text(text, encoding="utf-8")


def test_check_warnings_show_a_key_a_layer_name_and_a_language_escaped(project, monkeypatch, capsys):
    _rules(project, 'r: {"bad\\nFAKE: forged\\e[31mkey": 1}\n'
                    'layers:\n  - name: "a\\nFAKE3: x"\n    pattern: "lib/**"\n    forbidden_dependencies: []\n')
    _, _, err = _run(monkeypatch, capsys, "check", ".")
    _clean(err)
    assert "r.bad\\nFAKE: forged\\x1b[31mkey is not a key of the r section, ignored\n" in err
    assert "'a\\nFAKE3: x'" in err
    assert all(line.startswith("[headrace] ") for line in err.splitlines()), err
    # a wrong language is a refusal (design K1, line A1): its reason shows the value as written, escaped
    _rules(project, 'language: "py\\e[31m\\nFAKE2"\n')
    _, _, err = _run(monkeypatch, capsys, "check", ".")
    _clean(err)
    assert "(language at line 1 is 'py\\x1b[31m\\nFAKE2'; a right value is " in err, err
    assert all(line.startswith("[headrace] ") for line in err.splitlines()), err


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(__import__("os"), "geteuid")
                    or __import__("os").geteuid() == 0, reason="needs a user that permissions apply to")
def test_the_scan_warning_names_an_unreadable_directory_escaped(project, monkeypatch, capsys):
    locked = project / "app" / "lock\x1b[31m\nFAKE"
    locked.mkdir()
    locked.chmod(0)
    try:
        _, _, err = _run(monkeypatch, capsys, "check", ".")
    finally:
        locked.chmod(0o755)
    _clean(err)
    assert ("[headrace] WARNING: 1 directory cannot be read; the files in it were not scanned: "
            "app/lock\\x1b[31m\\nFAKE (") in err


def test_the_parse_warnings_of_an_ordinary_file_keep_their_four_lines(project, monkeypatch, capsys):
    _rules(project, "a: b: c\n")
    _, _, err = _run(monkeypatch, capsys, "check", ".")
    rules = "[headrace] WARNING: rules file cannot be parsed, using the default rules: "
    enforcement = ("[headrace] WARNING: enforcement layer configuration cannot be parsed, using the default rules and "
                   "exempting no files: rules.yaml ")
    assert err.count(YAML_REASON) == 2, err
    assert f"{rules}{project / '.headrace' / 'rules.yaml'} {YAML_REASON}" in err or \
        f"{rules}{(project / '.headrace' / 'rules.yaml').resolve()} {YAML_REASON}" in err, err
    assert f"{enforcement}{YAML_REASON}" in err


def test_a_parse_warning_shows_a_hostile_path_and_line_escaped_and_keeps_its_lines(project, monkeypatch, capsys):
    name = "c\x1b[31m\nFAKE.yaml"
    (project / name).write_text('k: "x\ty": z\n', encoding="utf-8")
    _, _, err = _run(monkeypatch, capsys, "check", ".", "--config", name)
    _clean(err)
    # The caret stands under the colon the error names (column 9), one column further than the raw line puts it: the
    # tab before it is written as two characters (queue row TX-1; until then this pinned the caret one column left)
    assert ("c\\x1b[31m\\nFAKE.yaml (mapping values are not allowed here\n  in \"<unicode string>\", line 1, "
            "column 9:\n    k: \"x\\ty\": z\n             ^)\n") in err


def test_a_record_with_its_own_lines_splits_at_line_feeds_alone():
    record = logging.LogRecord("headrace", logging.WARNING, __file__, 1, "a\u2028b\x1b\nc\rd", None, None)
    setattr(record, log.OWN_LINES, "b\x1b\nc\rd")
    formatted = log.get_logger().handlers[0].format(record)
    assert formatted == "[headrace] WARNING: a\\u2028b\\x1b\nc\\rd"
    setattr(record, log.OWN_LINES, "")  # no part named: the whole message on one line
    assert log.get_logger().handlers[0].format(record) == "[headrace] WARNING: a\\u2028b\\x1b\\nc\\rd"
    assert record.msg == "a\u2028b\x1b\nc\rd"


def test_the_mcp_server_logs_through_the_same_handler(capsys):
    from headrace import mcp_server
    mcp_server.write_log("Project: /p/q\x1b[31m\nFAKE")
    err = capsys.readouterr().err
    assert err == "[headrace] INFO: Project: /p/q\\x1b[31m\\nFAKE\n"


def test_caplog_sees_the_raw_message(caplog):
    with caplog.at_level(logging.WARNING, logger="headrace"):
        log.write_log("x\x1by", "warning")
    assert caplog.records[-1].getMessage() == "x\x1by"


def test_rules_check_shows_a_line_break_of_a_key_as_an_escape(project, monkeypatch, capsys):
    _rules(project, 'r: {"bad\\nFAKE: forged\\e[31mkey": 1}\n')
    _, out, _ = _run(monkeypatch, capsys, "rules", "check")
    _clean(out)
    assert "warning: rules file .headrace/rules.yaml: r.bad\\nFAKE: forged\\x1b[31mkey is not a key of the r section, " \
           "ignored\n" in out or "r.bad\\nFAKE: forged\\x1b[31mkey is not a key of the r section, ignored\n" in out


def test_rules_check_joins_the_lines_of_a_parse_warning_as_before(project, monkeypatch, capsys):
    _rules(project, "a: b: c\n")
    _, out, _ = _run(monkeypatch, capsys, "rules", "check")
    assert ("rules file cannot be parsed, using the default rules: .headrace/rules.yaml (mapping values are not allowed "
            'here in "<unicode string>", line 1, column 5: a: b: c ^)\n') in out, out
