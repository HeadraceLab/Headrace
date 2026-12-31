"""Two statements about rules check are exact.

- A scope that matches only files the scan does not collect (files of a language other than the scanned ones) leaves
  nothing to check, and the warning says the scope "matches no scanned source file", which holds in that case too.
- rules check takes a directory argument only (a file argument is an error), so the GUIDE says that it finds the root
  as check does for a directory argument, rather than "the same way" as check, which also takes files.
"""
import sys
from pathlib import Path

from headrace.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_a_scope_that_matches_only_files_of_other_languages_is_an_error(tmp_path, monkeypatch, capsys):
    root = tmp_path / "proj"
    for rel, text in {"src/app.py": "def run():\n    return 1\n", "lib/tool.go": "package lib\n",
                      "docs/notes.md": "notes\n", ".headrace/rules.yaml": 'scope: ["lib/**", "docs/**"]\n'}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    assert main() == 1  # an error since scope-empty: the project has a source file and the scope keeps none
    lines = capsys.readouterr().out.splitlines()
    assert "error: scope 'lib/**, docs/**' matches no source file of the project (it has 1), so no file is checked" \
        in lines, lines


def test_rules_check_rejects_a_file_argument(tmp_path, monkeypatch, capsys):
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path / "app.py")])
    assert main() == 2


def test_readme_says_rules_check_finds_the_root_as_for_a_directory_argument():
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "`rules check` finds the root the same way" not in text
    assert ("`rules check` takes a directory argument and finds the root as `check` does for a directory argument, "
            "with the same note") in text


def test_config_and_changelog_name_the_scanned_source_files():
    config = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert "a `scope` that matches no scanned source file" in config
    assert "a `scope` that matches no source file of the project" not in config
    changelog = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "a `scope` that matches no scanned source file" in changelog


def _naming_lines(tmp_path, monkeypatch, capsys, rules):
    root = tmp_path
    for rel, text in {"src/app.py": "def run():\n    return 1\n", ".headrace/rules.yaml": rules}.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(root)])
    main()
    return capsys.readouterr().out.splitlines()


def test_rules_check_reports_the_naming_style_values_that_constrain_nothing(tmp_path, monkeypatch, capsys):
    """rules check itself runs the naming-style lint on the rules file (mutant: the _lint_naming_styles call dropped
    from the lint of the rules file's keys); a style that names no style could check less, a refusal (design K1, line
    A1), where the loader reported it and the default applied (AZL-21)"""
    lines = _naming_lines(tmp_path / "proj", monkeypatch, capsys, 'naming:\n  functions: "snake_case|snakecase"\n')
    assert any(line.startswith("warning: naming.functions: 'snakecase' is not a known style and constrains nothing "
                               "(known styles: ") for line in lines), lines
    lines = _naming_lines(tmp_path / "refused", monkeypatch, capsys, 'naming:\n  classes: "|"\n')
    assert any(line.startswith("error: rules file cannot be loaded, a mistake in it would loosen the gate: "
                               ".headrace/rules.yaml (naming.classes at line 2 is '|'; a right value is ")
               for line in lines), lines
