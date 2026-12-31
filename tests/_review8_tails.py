"""Helpers shared by tests/test_review8_tails.py and tests/test_review8_tails_hygiene.py: writing a file, the
project fixture and a run of the command line."""
from pathlib import Path

import pytest

import sys

from headrace import cli


def write(path: Path, text: str = ""):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    write(root / "pyproject.toml")
    return root


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out
