"""rules check's info on a project's copy of a schema (the designer's consolidated reply of 2026-11-24, Q7 d): an info
for each copy in .headrace/ with the name of the format version this Headrace reads that differs from its schema, with the
command that writes it again; none for a copy that is the program's or that is absent; the exit code does not
change."""
import json
import sys
from pathlib import Path

import pytest

from headrace import cli, cli_init

PYTHON = {"pyproject.toml": "[project]\nname = 'shop'\n", "app/main.py": "def run_app():\n    return 1\n"}
CPP_FUNCTIONS = "".join(f"int add_{n}(int a) {{ return a + {i}; }}\n"
                        for i, n in enumerate(("one", "two", "three", "four", "five", "six")))
# A C++ part whose inferred naming differs from the family's defaults, so init writes .headrace/rules.cpp.yaml
CPP = {"native/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
       "native/lib.cpp": "namespace my_lib {\n" + CPP_FUNCTIONS + "}\n"}


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """init's last lines do not depend on the host (as tests/test_cli_init.py)"""
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def _write(root: Path, *parts: dict) -> Path:
    for files in parts:
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
    return root


def _main(monkeypatch, capsys, *argv):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    capsys.readouterr()
    code = cli.main()
    return code, capsys.readouterr().out


# ---------- rules check: the project's copy and the program's (d) ----------

def _infos(monkeypatch, capsys, root):
    code, out = _main(monkeypatch, capsys, "rules", "check", str(root), "--format", "json")
    return code, [f["message"] for f in json.loads(out) if f["level"] == "info" and "schema" in f["message"]]


def test_rules_check_is_silent_when_the_copies_are_the_program_s(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON, CPP)
    _main(monkeypatch, capsys, "init", str(root), "--schema")
    assert _infos(monkeypatch, capsys, root) == (0, [])


def test_rules_check_gives_an_info_for_each_copy_that_differs(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON, CPP)
    _main(monkeypatch, capsys, "init", str(root), "--schema")
    for name in ("rules.schema.v1.json", "rules.cpp.schema.v1.json"):
        (root / ".headrace" / name).write_text("{}\n", encoding="utf-8")
    code, infos = _infos(monkeypatch, capsys, root)
    assert code == 0
    assert infos == [
        ".headrace/rules.schema.v1.json differs from the schema of this Headrace; headrace rules schema > "
        ".headrace/rules.schema.v1.json writes it again",
        ".headrace/rules.cpp.schema.v1.json differs from the schema of this Headrace; headrace rules schema --family cpp > "
        ".headrace/rules.cpp.schema.v1.json writes it again"]


def test_rules_check_names_no_copy_that_is_absent(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON)
    _main(monkeypatch, capsys, "init", str(root))
    assert _infos(monkeypatch, capsys, root) == (0, [])


def test_rules_check_names_no_enforcement_copy(tmp_path, monkeypatch, capsys):
    """The copies compared are those of the rules files alone: a stale copy of enforcement.json's schema under its
    name gives no info"""
    root = _write(tmp_path, PYTHON)
    _main(monkeypatch, capsys, "init", str(root))
    (root / ".headrace" / "enforcement.schema.v1.json").write_text("{}\n", encoding="utf-8")
    assert _infos(monkeypatch, capsys, root) == (0, [])


def _schema_bytes():
    from headrace.config_schema import schema_text
    return schema_text("rules")


INFO = (".headrace/rules.schema.v1.json differs from the schema of this Headrace; headrace rules schema > "
        ".headrace/rules.schema.v1.json writes it again")


@pytest.mark.parametrize("data,named", [
    (b"\x80\x81 not UTF-8\n", True),  # cannot be decoded: an info (the review's L3)
    (lambda: _schema_bytes().encode("utf-8"), False),
    (lambda: b"\xef\xbb\xbf" + _schema_bytes().encode("utf-8"), False),  # with a byte order mark
    (lambda: _schema_bytes().replace("\n", "\r\n").encode("utf-16"), False),  # as Windows PowerShell 5.1 writes it
    (lambda: _schema_bytes().replace("{", "[", 1).encode("utf-16"), True),
], ids=["undecodable", "utf-8", "utf-8-bom", "utf-16", "utf-16-other"])
def test_a_copy_is_read_by_its_encoding(data, named, tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, PYTHON)
    _main(monkeypatch, capsys, "init", str(root))
    (root / ".headrace" / "rules.schema.v1.json").write_bytes(data() if callable(data) else data)
    assert _infos(monkeypatch, capsys, root) == (0, [INFO] if named else [])


def test_a_directory_of_a_copy_s_name_is_not_named(tmp_path, monkeypatch, capsys):
    """The review's N2: no regular file, nothing the command could write again"""
    root = _write(tmp_path, PYTHON)
    _main(monkeypatch, capsys, "init", str(root))
    (root / ".headrace" / "rules.schema.v1.json").mkdir()
    assert _infos(monkeypatch, capsys, root) == (0, [])


def test_config_md_quotes_the_info_as_the_program_words_it():
    text = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert f"`{INFO}`" in text
