"""headrace rules schema (headrace.cli_rules_schema; brief schema of 2026-11-24, item 2): it prints the schema of the
file --file names as JSON, reads no project, and refuses the options of rules check, as rules check refuses its own."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from test_config_schema import _schemas

SRC = Path(__file__).resolve().parent.parent / "src" / "headrace"


def _cli(*args, cwd=None):
    proc = subprocess.run([sys.executable, "-m", "headrace.cli", *args], capture_output=True, text=True, cwd=cwd,
                          env={**os.environ, "PYTHONPATH": str(SRC.parent)})
    return proc.returncode, proc.stdout, proc.stderr


@pytest.mark.parametrize("args, name", [((), "rules"), (("--file", "rules"), "rules"),
                                        (("--file", "enforcement"), "enforcement"),
                                        (("--file", "family", "--family", "go"), "family go"),
                                        (("--family", "r"), "family r")])
def test_the_command_prints_the_schema_as_json(args, name, tmp_path):
    """Two-space indent, the generator's key order, a trailing newline; it reads no project (a rules file that cannot
    be parsed in the working directory changes nothing)"""
    (tmp_path / ".headrace").mkdir()
    (tmp_path / ".headrace" / "rules.yaml").write_text("naming: [\n", encoding="utf-8")
    code, out, err = _cli("rules", "schema", *args, cwd=tmp_path)
    assert (code, err) == (0, "")
    assert json.loads(out) == _schemas()[name]
    assert out == json.dumps(_schemas()[name], indent=2, ensure_ascii=True) + "\n"


@pytest.mark.parametrize("args", [("--file", "family"), ("--file", "rules", "--family", "go"),
                                  ("--family", "javascript"), ("--file", "other"), ("sub",), ("--families",),
                                  ("--config", "x.yaml"), ("--format", "json")])
def test_the_command_refuses_what_it_cannot_print(args):
    code, out, err = _cli("rules", "schema", *args)
    assert code == 2 and out == "" and err.startswith(("error: ", "usage: "))


@pytest.mark.parametrize("args", [("--file", "rules"), ("--family", "go")])
def test_rules_check_refuses_the_options_of_rules_schema(args, tmp_path):
    code, out, err = _cli("rules", "check", str(tmp_path), *args)
    assert code == 2 and "rules schema" in err


@pytest.mark.parametrize("path", [".", "./", "CWD"])
def test_rules_schema_takes_the_defaults_of_rules_check_s_options(path, tmp_path):
    """A path of . (or another name of the current directory) and --format text are the parser's defaults, which
    rules schema cannot tell from options not given (review F11)"""
    code, out, err = _cli("rules", "schema", str(tmp_path) if path == "CWD" else path, "--format", "text", cwd=tmp_path)
    assert code == 0 and json.loads(out) == _schemas()["rules"], err


@pytest.mark.parametrize("args, words", [(("--file", "family"), "needs --family (one of python, js, go"),
                                         (("--file", "enforcement", "--family", "go"), "--family names the family"),
                                         (("--config", "x.yaml"), "--config belongs to rules check"),
                                         (("--config", "x.yaml", "--families"), "--config, --families belong to")])
def test_each_refusal_names_what_is_missing_or_misplaced(args, words):
    code, out, err = _cli("rules", "schema", *args)
    assert code == 2 and err.startswith("error: ") and words in err, err
