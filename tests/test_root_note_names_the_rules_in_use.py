"""Finding k5l1-x1: the note of a planted project marker (row C13-3, design K5 line L1) says that the rules file of
the project above "is not used". That is true only where the rules file in use is another: when --config names that
very file, check and rules check read it (config_files.shared_file_path takes the file named at launch), and the
note must not say it is not used. Where --config names another file, or none, the file above is indeed not used and
the note stays."""
import sys

import pytest

from headrace.cli import main

NOTE = ("note: sub/package.json makes sub the project root; the rules file .headrace/rules.yaml of the project above "
        "it is not used")
RULES = "layers: []\nforbidden_patterns:\n  dangerous_calls: true\n  severity: error\n"


def _tree(root):
    for rel, text in {".headrace/rules.yaml": RULES, "other.yaml": "layers: []\n", "sub/package.json": "{}",
                      "sub/x.py": "def f(x):\n    return eval(x)\n"}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _run(root, monkeypatch, capsys, *args):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    code = main()
    return code, capsys.readouterr().err.splitlines()


@pytest.mark.parametrize("named", [".headrace/rules.yaml", "absolute"])
def test_check_with_config_naming_the_rules_above_does_not_say_they_are_not_used(tmp_path, monkeypatch, capsys,
                                                                                  named):
    root = _tree(tmp_path / "proj")
    config = str(root / ".headrace" / "rules.yaml") if named == "absolute" else named
    code, err = _run(root, monkeypatch, capsys, "check", "sub/x.py", "--config", config)
    assert code == 1, err  # the named rules are applied: the dangerous call is an error
    assert NOTE not in err and "is not used" not in "\n".join(err), err


def test_rules_check_with_config_naming_the_rules_above_does_not_say_they_are_not_used(tmp_path, monkeypatch, capsys):
    root = _tree(tmp_path / "proj")
    _, err = _run(root, monkeypatch, capsys, "rules", "check", "sub", "--config", ".headrace/rules.yaml")
    assert NOTE not in err, err


@pytest.mark.parametrize("config", [None, "other.yaml"])
def test_the_note_stays_where_the_rules_above_are_not_used(tmp_path, monkeypatch, capsys, config):
    root = _tree(tmp_path / "proj")
    code, err = _run(root, monkeypatch, capsys, "check", "sub/x.py", *(("--config", config) if config else ()))
    assert code == 0 and NOTE in err, err  # the rules above are not read: the dangerous call is not checked
    _, err = _run(root, monkeypatch, capsys, "rules", "check", "sub", *(("--config", config) if config else ()))
    assert NOTE in err, err
