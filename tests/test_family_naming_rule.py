"""Step D4 of rules per language (the designer's third reply, D3 point 11; row R3-17): one rule for every output
meant for a person. A family of one language is written by its plain name (python, go, rust, php, csharp, swift, cpp,
r), a family of several as "<family> = <languages>" joined by " + " (js = JavaScript + TypeScript, jvm = Java + Kotlin):
the designer's Part B 1, which replaces his earlier cpp = C++ and csharp = C#. One function (languages.family_label)
does it, and every output that names a family uses it. JSON keys and source strings name the family as the registry
does."""
from pathlib import Path

import pytest

from headrace.languages import FAMILY_NAMES, family_label

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"


def test_the_one_rule_of_naming_a_family():
    assert {family: family_label(family) for family in FAMILY_NAMES} == {
        "python": "python", "js": "js = JavaScript + TypeScript", "go": "go", "jvm": "jvm = Java + Kotlin",
        "rust": "rust", "php": "php", "csharp": "csharp", "swift": "swift", "cpp": "cpp", "r": "r"}


def test_no_other_function_builds_a_family_label():
    """What a family holds is put into words in languages.family_label only (config_infer_families.family_holds,
    which always wrote it, is gone)"""
    import headrace.config_infer_families as infer
    assert not hasattr(infer, "family_holds")
    found = [path.name for path in SRC.rglob("*.py") if path.name != "languages.py"
             and "LANGUAGE_TITLES[name] for name in LANGUAGE_NAMES if language_family(name) == family"
             in path.read_text(encoding="utf-8")]
    assert found == []


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


CPP = {"native/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
       "native/lib.cpp": "int add_one(int a) { return a + 1; }\n"}
GO = {"svc/go.mod": "module x/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc Main() {}\n"}
PY = {"pyproject.toml": "[project]\nname = 'p'\n", "app/main.py": "def run():\n    return 1\n"}


@pytest.mark.parametrize("family, label", [("cpp", "cpp"), ("go", "go")])
def test_the_outputs_of_rules_check_and_check_name_a_family_by_the_rule(tmp_path, family, label):
    from headrace import Headrace
    from headrace.cli_check_output import family_lines
    from headrace.cli_rules import lint_rules
    files = {**PY, **(CPP if family == "cpp" else GO),
             ".headrace/rules.yaml": "language: [python, go, cpp]\n",
             f".headrace/rules.{family}.yaml": "size: {max_file_lines: 400}\nunused_imports: {enabled: true}\n"}
    root = _write(tmp_path, files)
    messages = [f["message"] for f in lint_rules(root, families=True)]
    assert f"rules file of the family {label}: .headrace/rules.{family}.yaml" in messages
    assert f".headrace/rules.{family}.yaml: unused_imports has no effect for the files of the family {label}" in messages
    assert any(m.startswith(f"family {label}: ") for m in messages)
    assert any(m.startswith(f"{label}: size.max_file_lines = 400 (") for m in messages)
    thresholds = Headrace(str(root), baseline=False).directory_thresholds()
    assert family in thresholds["by_family"]  # JSON keys stay the registry's names
    assert family_lines(thresholds)[0].startswith(f"Thresholds of {label}: ")


def test_the_unknown_name_lists_the_families_by_the_rule(tmp_path):
    from headrace.cli_rules import lint_rules
    root = _write(tmp_path, {**PY, ".headrace/rules.yaml": "languages:\n  cobol: {}\n"})
    names = ", ".join(map(family_label, FAMILY_NAMES))
    assert any(m["message"].endswith(f"languages.cobol is not a language family, ignored (the families: {names})")
               for m in lint_rules(root))
