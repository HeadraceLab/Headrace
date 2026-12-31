"""Step D3 of rules per language (design 0.3.3, section 6, row "init and generate_rules"; decision 4; answer C5;
test 11): in a project of several language families, headrace init writes the shared file as before and one family
file per family the scan records as a project language, holding only the keys that differ from the family's
built-in defaults, with a header comment that names the family and what it holds and points to rules check; no file
when nothing differs, and one printed line saying so; --single-file writes languages sections instead, by the same
rule; a project of one family gets one file, as before. The output passes rules check in both forms."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace, cli, cli_init
from headrace.cli_init_families import family_file_rules  # a family's rules but its size limits (design D)
from headrace.cli_rules import lint_rules
from headrace.languages import language_family

PYTHON = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "app/main.py": "def run_app():\n    return 1\n",
    "app/util.py": "def helper():\n    return 2\n",
}
GO = {"svc/go.mod": "module example.com/svc\n\ngo 1.21\n", "svc/main.go": "package main\n\nfunc Main() {}\n"}
CPP_FUNCTIONS = "".join(f"int add_{n}(int a) {{ return a + {i}; }}\n"
                        for i, n in enumerate(("one", "two", "three", "four", "five", "six")))
CPP = {"native/CMakeLists.txt": "cmake_minimum_required(VERSION 3.10)\n",
       "native/lib.cpp": "namespace my_lib {\n" + CPP_FUNCTIONS + "}\n"}
# The primary family is never named (its rules are the shared file's, R3-20; the lead's ruling 2), and the words are
# the reply's "the rules already in effect" (ruling 3)
NOTHING_DIFFERS = "no family file for {families}: nothing in {their} rules differs from the rules already in effect"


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


def _init(monkeypatch, capsys, root: Path, *flags) -> str:
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    assert cli.main() == 0
    return capsys.readouterr().out


def _family_files(root: Path):
    return sorted(path.name for path in (root / ".headrace").glob("rules.*.yaml"))


def _body(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _own_files(root: Path):
    """The family files whose rules hold more than the family's size limits (since design D every family init writes
    for has a family file holding its size; the designer's ruling 3)"""
    return sorted(_own_rules(root))


def _own_rules(root: Path) -> dict:
    """{name: its rules but the size limits} of each family file whose rules hold more than a size (since design D,
    the designer's ruling 3, every family init writes for has a family file with its size limits)"""
    found = {path.name: {key: value for key, value in _body(path).items() if key != "size"}
             for path in sorted((root / ".headrace").glob("rules.*.yaml"))}
    return {name: rules for name, rules in found.items() if rules}


def test_a_project_of_one_family_gets_one_file_and_no_family_line(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON)
    out = _init(monkeypatch, capsys, root)
    assert _family_files(root) == []
    assert "no family file" not in out and family_file_rules(_body(root / ".headrace" / "rules.yaml").get("languages") or {}) == {}  # the header names the key (brief cfg, item 7)
    assert family_file_rules(Headrace(str(root)).generate_rules().get("languages") or {}) == {}


def test_several_families_where_nothing_differs_get_a_family_file_of_their_size_and_no_line(tmp_path, monkeypatch,
                                                                                           capsys):
    """Since design D (the designer's ruling 3) every family other than the primary gets its family file, holding its
    size limits; no line names a family without a file"""
    root = _write(tmp_path / "p", PYTHON, GO)
    assert Headrace(str(root)).languages == ("python", "go")
    out = _init(monkeypatch, capsys, root)
    assert _family_files(root) == ["rules.go.yaml"] and _own_rules(root) == {}
    assert not [line for line in out.splitlines() if line.startswith("no family file")]
    assert family_file_rules(_body(root / ".headrace" / "rules.yaml").get("languages") or {}) == {}  # the header names the key (brief cfg, item 7)


def test_a_family_whose_inferred_rules_differ_gets_a_file_with_only_those_keys(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    assert Headrace(str(root)).languages == ("python", "cpp", "go")
    shared_alone = _write(tmp_path / "q", PYTHON)
    out = _init(monkeypatch, capsys, root)
    assert _family_files(root) == ["rules.cpp.yaml", "rules.go.yaml"]
    assert _own_rules(root) == {"rules.cpp.yaml": {"naming": {"functions": "snake_case"}}}
    family_file = root / ".headrace" / "rules.cpp.yaml"
    header = [line for line in family_file.read_text(encoding="utf-8").splitlines() if line.startswith("#")]
    assert "family cpp," in header[0] and any("headrace rules check" in line for line in header)
    assert "created .headrace/rules.cpp.yaml" in out.splitlines()
    assert not [line for line in out.splitlines() if line.startswith("no family file")]
    # the shared file holds what it held before, its sub-project comment aside
    _init(monkeypatch, capsys, shared_alone)
    assert _body(root / ".headrace" / "rules.yaml")["naming"] == _body(shared_alone / ".headrace" / "rules.yaml")["naming"]


def test_single_file_writes_a_languages_section_instead_by_the_same_rule(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    out = _init(monkeypatch, capsys, root, "--single-file")
    assert _family_files(root) == []
    rules = _body(root / ".headrace" / "rules.yaml")
    assert family_file_rules(rules["languages"]) == {"cpp": {"naming": {"functions": "snake_case"}}}
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "  # cpp: " in text and "headrace rules check" in text.split("languages:", 1)[1]
    # design D: go's section holds its size limits, so no line names it as a family without a section
    assert not [line for line in out.splitlines() if line.startswith("no languages section")]
    assert list(rules["languages"]["go"]) == ["size"]


def test_generate_rules_gives_the_family_rules_init_writes(tmp_path):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    rules = Headrace(str(root)).generate_rules()
    assert family_file_rules(rules["languages"]) == {"cpp": {"naming": {"functions": "snake_case"}}}
    assert list(rules)[-1] == "notes"
    assert family_file_rules(Headrace(str(_write(tmp_path / "q", PYTHON, GO))).generate_rules().get("languages") or {}) == {}


def test_a_family_seen_through_stray_files_gets_no_file(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, {"tools/lib.cpp": CPP["native/lib.cpp"]})
    assert "cpp" not in Headrace(str(root)).languages
    out = _init(monkeypatch, capsys, root)
    assert _family_files(root) == ["rules.go.yaml"] and "cpp" not in out


def test_the_primary_family_s_differing_keys_are_in_the_shared_file_only(tmp_path, monkeypatch, capsys):
    """The designer's third reply, D3 point 5 (R3-20): one place; the shared file holds the primary family's rules, as
    before, and no family file repeats them (D3 wrote rules.cpp.yaml here)"""
    root = _write(tmp_path / "p", {"CMakeLists.txt": CPP["native/CMakeLists.txt"], "src/lib.cpp": CPP["native/lib.cpp"],
                                   "src/a.cpp": CPP["native/lib.cpp"].replace("add_", "sub_")}, GO)
    assert Headrace(str(root)).languages[0] == "cpp"
    _init(monkeypatch, capsys, root)
    assert "rules.cpp.yaml" not in _family_files(root) and _own_rules(root) == {}  # cpp's size: languages.cpp
    assert _body(root / ".headrace" / "rules.yaml")["naming"]["functions"] == "snake_case"


@pytest.mark.parametrize("flags", [(), ("--single-file",)], ids=["files", "single-file"])
@pytest.mark.parametrize("parts", [(PYTHON, GO, CPP), (PYTHON, GO), (PYTHON,)], ids=["cpp", "go", "one"])
def test_init_s_output_passes_rules_check_in_both_forms(tmp_path, monkeypatch, capsys, flags, parts):
    """Test 11 of the design"""
    root = _write(tmp_path / "p", *parts)
    _init(monkeypatch, capsys, root, *flags)
    findings = lint_rules(root)
    assert [f for f in findings if f["level"] in ("error", "warning")] == []


def test_the_commit_step_names_the_family_files_written(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    out = _init(monkeypatch, capsys, root)
    assert ("  - commit .headrace/rules.yaml, .headrace/rules.cpp.yaml and .headrace/rules.go.yaml to the repository; "
            ".headrace/cache comes with its own .gitignore") in out.splitlines()


def test_an_existing_family_file_is_left_unchanged_without_force(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO, CPP, {".headrace/rules.cpp.yaml": "size: {max_file_lines: 9}\n"})
    out = _init(monkeypatch, capsys, root)
    assert ".headrace/rules.cpp.yaml exists, left unchanged (use --force to overwrite)" in out.splitlines()
    assert _body(root / ".headrace" / "rules.cpp.yaml") == {"size": {"max_file_lines": 9}}
    out = _init(monkeypatch, capsys, root, "--force")
    assert "overwrote .headrace/rules.cpp.yaml" in out.splitlines()
    from headrace.config_size_block import family_sizes  # with its size limits (design D, ruling 3)
    assert _body(root / ".headrace" / "rules.cpp.yaml") == {"naming": {"functions": "snake_case"},
                                                             "size": family_sizes("cpp")}


R_FUNCTIONS = "".join(f"add{n}Value <- function(x) {{\n  x + 1\n}}\n" for n in ("One", "Two", "Three", "Four", "Five",
                                                                               "Six"))


@pytest.mark.parametrize("parts, family", [
    ({"CMakeLists.txt": CPP["native/CMakeLists.txt"], "src/lib.cpp": CPP["native/lib.cpp"],
      "src/b.cpp": CPP["native/lib.cpp"].replace("add_", "sub_")}, "cpp"),
    ({"DESCRIPTION": "Package: demo\nVersion: 0.1\n", "R/calc.R": R_FUNCTIONS,
      "R/more.R": R_FUNCTIONS.replace("add", "sub")}, "r")], ids=["cpp", "r"])
def test_a_project_of_one_family_with_inferred_styles_gets_one_file(tmp_path, monkeypatch, capsys, parts, family):
    """Design 6, "for one language: one file, as today" (review of D3, finding 2): C++ and R are the families whose
    styles are inferred, so they are the projects of one family where a family file could appear"""
    root = _write(tmp_path / "p", parts)
    guard = Headrace(str(root))
    assert {language_family(language) for language in guard.languages} == {family}
    out = _init(monkeypatch, capsys, root)
    assert _family_files(root) == [] and "no family file" not in out
    assert family_file_rules(_body(root / ".headrace" / "rules.yaml").get("languages") or {}) == {}  # the header names the key (brief cfg, item 7)


JVM = {"jv/pom.xml": "<project><modelVersion>4.0.0</modelVersion></project>\n",
       "jv/src/main/java/App.java": "public class App {\n    public void run() {}\n}\n"}
JS_ROOT = {"package.json": "{\"name\": \"web\"}\n", "src/app.js": "function run() { return 1; }\n",
           "src/util.js": "function helper() { return 2; }\n"}


@pytest.mark.parametrize("parts, line", [((PYTHON, GO, JVM), None), ((PYTHON, JS_ROOT), None)], ids=["jvm", "js"])
def test_the_one_line_says_what_a_family_of_two_languages_holds(tmp_path, monkeypatch, capsys, parts, line):
    """Design 4 and answer G7, T-37 (review of D3, finding 3). JS/TS beside a Python primary is no project language,
    so it is named by no line (the designer's answer Q11 of 2026-11-24); since design D go and jvm get their family
    files (their size limits), so no line names them either"""
    root = _write(tmp_path / "p", *parts)
    out = _init(monkeypatch, capsys, root).splitlines()
    assert line in out if line else not [text for text in out if text.startswith("no family file")]
