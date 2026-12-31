"""The project languages in the configuration (multi-language design, section 4; test 44 of section 12):
ConfigManager.get_languages() and ConfigManager.languages, the rules-file language key (one name or a list, the
primary first) and its lint, and the list forms of HEADRACE_LANGUAGE and --language."""
import argparse
import json
import logging
from pathlib import Path
from unittest.mock import patch

import pytest

from headrace import cli
from headrace.cli_commands import RULES_TOP_LEVEL_KEYS, lint_rules
from headrace.config import ConfigManager

NAMES = "python, javascript, typescript, go, java, kotlin, rust, php, csharp, swift, cpp, r"
UNKNOWN = "'cobol'"


def _refusal(rules_file: str) -> str:
    """The start of the refusal of a wrong language key (design K1, line A1: the detected languages can be fewer than
    the written ones): the rules file cannot be loaded, and its reason gives the key's place"""
    return f"rules file cannot be loaded, a mistake in it would loosen the gate: {rules_file} (language at line 1 is "


def _invalid(given: str) -> str:
    """The warning for a wrong language key: what the key takes, once, then what was given (queue row LW-1)"""
    return f"language should be a language name ({NAMES}) or a list of them, not {given}, detecting the languages instead"


def _rules(root: Path, text: str) -> Path:
    target = root / ".headrace" / "rules.yaml"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return root


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- 44. get_languages and the rules key ----------

@pytest.mark.parametrize("text, expected", [
    ("", ()),
    ("language: null\n", ()),
    ("language: []\n", ()),
    ("language: go\n", ("go",)),
    ("language: TypeScript\n", ("typescript",)),
    ("language: typescript, go\n", ("typescript", "go")),
    ("language: [typescript, go]\n", ("typescript", "go")),
    ("language: [go, typescript, go]\n", ("go", "typescript")),
    ("language:\n  - rust\n  - ' cpp '\n", ("rust", "cpp")),
])
def test_the_language_key_gives_the_set_primary_first(tmp_path, caplog, text, expected):
    manager = ConfigManager(_rules(tmp_path, text))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert manager.get_languages() == expected
    assert _warnings(caplog) == []


@pytest.mark.parametrize("text, reason", [
    ("language: cobol\n", UNKNOWN),
    ("language: [go, cobol]\n", "a list holding 'cobol'"),
    ("language: 3\n", "a number"),
    ("language: [go, 3]\n", "a list holding a number"),
    ("language: {name: go}\n", "a mapping"),
    ("language: [[go]]\n", "a list holding a list"),
])
def test_an_invalid_language_key_is_a_refusal_said_once(tmp_path, caplog, text, reason):
    root = _rules(tmp_path, text)
    manager = ConfigManager(root)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert manager.get_languages() == ()
        assert manager.get_languages() == ()
        manager.language = "go"
        manager.config
    warnings = _warnings(caplog)
    assert len(warnings) == 1 and warnings[0].startswith(_refusal(root / ".headrace" / "rules.yaml")), warnings


@pytest.mark.parametrize("text, reason", [
    ("language: cobol\n", UNKNOWN),
    ("language: 3\n", "a number"),
    ("language: {name: go}\n", "a mapping"),
])
def test_check_refuses_with_the_reason_and_detects_the_languages(tmp_path, caplog, capsys, text, reason):
    """check detects the languages and refuses every file: the rules file cannot be loaded (design K1, line A1)"""
    def run(rules):
        root = _rules(tmp_path / str(len(list(tmp_path.iterdir()))), rules)
        (root / "pyproject.toml").write_text("", encoding="utf-8")
        (root / "a.py").write_text("A = 1\n", encoding="utf-8")
        caplog.clear()
        with patch("sys.argv", ["headrace", "check", str(root), "--format", "json"]), \
                caplog.at_level(logging.WARNING, logger="headrace"):
            code = cli.main()
        return root, code, json.loads(capsys.readouterr().out)

    _, plain_code, plain = run("")
    root, code, result = run(text)
    assert code == 1  # a refusal: no file passes (design K1, line A1)
    assert result.get("languages") == plain.get("languages")
    assert any(warning.startswith(_refusal(root / ".headrace" / "rules.yaml")) for warning in _warnings(caplog))


def test_get_languages_without_a_rules_file_is_empty(tmp_path):
    assert ConfigManager(tmp_path).get_languages() == ()


def test_get_languages_is_readable_before_the_language_and_keeps_the_defaults(tmp_path):
    manager = ConfigManager(_rules(tmp_path, "language: [go, python]\n"))
    assert manager.get_languages() == ("go", "python")
    manager.language = "go"
    assert manager.get_naming_config()["functions"] != "snake_case"


def test_get_languages_returns_a_tuple(tmp_path):
    assert isinstance(ConfigManager(_rules(tmp_path, "language: [go]\n")).get_languages(), tuple)


# ---------- 44. ConfigManager.languages ----------

def test_languages_follows_the_language_until_set(tmp_path):
    manager = ConfigManager(tmp_path)
    assert manager.languages == ("python",)
    manager.language = "go"
    assert manager.languages == ("go",)
    manager.languages = ("typescript", "go")
    assert manager.languages == ("typescript", "go")
    assert manager.language == "go"
    assert ConfigManager(tmp_path, language="rust").languages == ("rust",)


def test_languages_is_set_as_a_tuple(tmp_path):
    manager = ConfigManager(tmp_path)
    manager.languages = ["typescript", "go"]
    assert manager.languages == ("typescript", "go")


# ---------- 44. the lint ----------

def _findings(root: Path):
    return [(f["level"], f["message"]) for f in lint_rules(root)]


def test_language_is_a_known_top_level_key(tmp_path):
    assert "language" in RULES_TOP_LEVEL_KEYS
    findings = _findings(_rules(tmp_path, "language: [python, go]\n"))
    assert not any("'language'" in m for _, m in findings), findings
    assert not any(level == "error" for level, _ in findings), findings


@pytest.mark.parametrize("text, reason", [
    ("language: [python, cobol]\n", "a list holding 'cobol'"),
    ("language: 3\n", "a number"),
    ("language: {name: go}\n", "a mapping"),
])
def test_rules_check_reports_an_invalid_language_once_as_an_error(tmp_path, text, reason):
    findings = _findings(_rules(tmp_path, text))
    errors = [m for level, m in findings if level == "error"]
    assert len(errors) == 1 and errors[0].startswith(_refusal(".headrace/rules.yaml")), errors


# ---------- 44. HEADRACE_LANGUAGE and --language take a list ----------

def _check_language(argv):
    return cli.create_parser().parse_args(["check", ".", *argv]).language


@pytest.mark.parametrize("value, expected", [
    ("python", "python"),
    ("Go", "go"),
    ("typescript,go", "typescript,go"),
    (" typescript , go , typescript", "typescript,go"),
])
def test_the_language_option_takes_a_list(value, expected):
    assert _check_language(["--language", value]) == expected
    assert _check_language(["-l", value]) == expected


def test_the_language_option_rejects_an_unknown_name(capsys):
    with pytest.raises(SystemExit) as raised:
        _check_language(["-l", "go,cobol"])
    assert raised.value.code == 2
    assert f"language should be a language name ({NAMES}) or a list of them, not 'cobol'" in capsys.readouterr().err


def test_the_language_option_help_lists_the_names():
    for action in cli.create_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            option = next(a for a in action.choices["check"]._actions if "--language" in a.option_strings)
            assert option.help.endswith(f": {NAMES}")
            assert list(option.choices) == NAMES.split(", ") and "typescript,go" in option.choices


def _env_language(monkeypatch, tmp_path, value):
    from headrace import mcp_server
    seen = {}

    def fake_headrace(path, config_path=None, language=None):
        seen["language"] = language
        return seen

    monkeypatch.setattr(mcp_server, "Headrace", fake_headrace)
    monkeypatch.setenv("HEADRACE_PROJECT", str(tmp_path))
    if value is None:
        monkeypatch.delenv("HEADRACE_LANGUAGE", raising=False)
    else:
        monkeypatch.setenv("HEADRACE_LANGUAGE", value)
    mcp_server.create_guard_from_env()
    return seen["language"]


@pytest.mark.parametrize("value, expected", [
    (None, None),
    ("", None),
    ("go", "go"),
    ("Kotlin", "kotlin"),
    ("typescript, go", "typescript,go"),
])
def test_headrace_language_takes_a_list(monkeypatch, tmp_path, value, expected):
    assert _env_language(monkeypatch, tmp_path, value) == expected


def test_an_unknown_name_in_headrace_language_is_logged_and_ignored(monkeypatch, tmp_path, caplog):
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _env_language(monkeypatch, tmp_path, "go,cobol") is None
    assert _warnings(caplog) == [f"HEADRACE_LANGUAGE ignored (language should be a language name ({NAMES}) or a list of "
                                 f"them, not 'cobol'); detecting the languages instead"]


# ---------- the unknown name in the reason: repr-escaped, cut at 40 characters ----------

HOSTILE = [
    ("x\nfake: forged line\x1b[31mred", "'x\\nfake: forged line\\x1b[31mred'"),
    ("q" * 1000, "'" + "q" * 40 + "...'"),
    ("pyhton", "'pyhton'"),  # an ordinary name: the text of today
]


def _unknown(shown: str) -> str:
    return f"language should be a language name ({NAMES}) or a list of them, not {shown}"


def _one_safe_line(text: str) -> None:
    assert "\n" not in text and "\r" not in text and "\x1b" not in text, text


@pytest.mark.parametrize("name, shown", HOSTILE)
def test_the_language_option_shows_the_name_escaped_and_cut(capsys, name, shown):
    with pytest.raises(SystemExit):
        _check_language(["-l", name])
    line = next(line for line in capsys.readouterr().err.splitlines() if "language should be" in line)
    assert line.endswith(_unknown(shown))
    _one_safe_line(line)


@pytest.mark.parametrize("name, shown", HOSTILE)
def test_headrace_language_shows_the_name_escaped_and_cut(monkeypatch, tmp_path, caplog, name, shown):
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _env_language(monkeypatch, tmp_path, name) is None
    assert _warnings(caplog) == [f"HEADRACE_LANGUAGE ignored ({_unknown(shown)}); detecting the languages instead"]
    _one_safe_line(_warnings(caplog)[0])


def _yaml_name(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace("\n", "\\n").replace("\x1b", "\\e") + '"'


@pytest.mark.parametrize("name, shown", HOSTILE)
def test_the_rules_file_shows_the_name_escaped_and_cut(tmp_path, caplog, capsys, name, shown):
    root = _rules(tmp_path / "p", f"language: {_yaml_name(name)}\n")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text("A = 1\n", encoding="utf-8")
    with patch("sys.argv", ["headrace", "check", str(root), "--format", "json"]), \
            caplog.at_level(logging.WARNING, logger="headrace"):
        cli.main()
    capsys.readouterr()
    # a refusal (design K1, line A1): its reason gives the value as written, on one safe line
    expected = [warning for warning in _warnings(caplog)
                if warning.startswith(_refusal(root / ".headrace" / "rules.yaml"))]
    assert len(expected) == 1, _warnings(caplog)
    _one_safe_line(expected[0])
    errors = [m for level, m in _findings(root) if level == "error"]
    assert len(errors) == 1 and errors[0].startswith(_refusal(".headrace/rules.yaml")), errors
