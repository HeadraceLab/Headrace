"""RuleUI without a rules file (its fallback): what it shows and starts from is the rules in effect for the project,
found as a check without a rules file finds them (the lead's rulings of 2026-11-29 on designer10-fallback)."""
import re

import pytest
from pathlib import Path

from _size_limits import CLASS, FILE, FUNCTION, limit
from headrace.checkers.naming import NamingChecker
from headrace.rule_ui import RuleUI


def _write(root: Path, files) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def test_the_language_is_detected_with_the_project_s_gitignore(tmp_path):
    """A Go module under a directory .gitignore leaves out, beside Python files without a marker: the check reads the
    project as Python (the Go files are not scanned), so the fallback shows Python's naming, not Go's (review of
    designer10-small, low 3). Mutant: the detection without the .gitignore index"""
    files = {".gitignore": "gen/\n", "gen/go.mod": "module x\n\ngo 1.22\n", "src/app.py": "def run():\n    return 1\n"}
    files.update({f"gen/a/f{i}.go": f"package a\n\nfunc Run{i}() int {{ return 1 }}\n" for i in range(4)})
    root = _write(tmp_path, files)
    assert RuleUI(str(root)).load_config()["naming"] == NamingChecker.default_naming("python")


SENTENCE = ("which `RuleUI(\".\").apply_template(\"python_standard\")` does not write into an existing rules file; "
            "without a rules file it starts from the naming in effect, the naming defaults of the project's language, "
            "which hold the `files` style of the languages that have one (`snake_case` for Python, Go and Rust, "
            "`PascalCase` for Java and Kotlin, `snake_case|kebab-case` for R)")


def test_python_standard_writes_files_snake_case_only_where_the_api_document_says(tmp_path):
    """docs/API.md on RuleUI (review of designer10-small, low 4): the rules file's naming without a files style gets none
    from python_standard; without a rules file the fallback's naming in effect holds files: snake_case"""
    import yaml
    kept = _write(tmp_path / "kept", {"app/a.py": "", ".headrace/rules.yaml": "naming:\n  functions: snake_case\n"})
    assert RuleUI(str(kept)).apply_template("python_standard") is True
    written = yaml.safe_load((kept / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert "files" not in written["naming"]
    bare = _write(tmp_path / "bare", {"app/a.py": ""})
    assert RuleUI(str(bare)).apply_template("python_standard") is True
    written = yaml.safe_load((bare / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert written["naming"]["files"] == "snake_case"
    js = _write(tmp_path / "js", {"package.json": '{"name": "x"}\n', "src/a.js": "export function run() {}\n"})
    assert RuleUI(str(js)).apply_template("python_standard") is True
    written = yaml.safe_load((js / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))
    assert "files" not in written["naming"]  # JavaScript's defaults hold no files style (review of followups-1130)
    from headrace.checkers.naming import NamingChecker
    from headrace.languages import LANGUAGE_NAMES
    assert {name: NamingChecker.default_naming(name).get("files") for name in LANGUAGE_NAMES
            if NamingChecker.default_naming(name).get("files")} == {
        "python": "snake_case", "go": "snake_case", "rust": "snake_case", "java": "PascalCase", "kotlin": "PascalCase",
        "r": "snake_case|kebab-case"}  # what the sentence lists
    api = (Path(__file__).resolve().parents[1] / "docs" / "API.md").read_text(encoding="utf-8")
    assert SENTENCE in api


def test_the_naming_follows_the_reach_of_the_shared_rules(tmp_path):
    """A root package.json without a JavaScript file beside a Go module: the shared naming reaches Go's files (the
    designer's answer 7 (ii) of 2026-11-28), and the check uses Go's styles; the fallback shows them, not
    JavaScript's (the lead's ruling 1 on designer10-fallback). Mutant: the detected primary in place of the reach"""
    from headrace import Headrace
    files = {"package.json": '{"name": "x"}\n', "go.mod": "module x\n\ngo 1.22\n"}
    files.update({f"pkg/f{i}.go": f"package pkg\n\nfunc Run{i}() int {{ return 1 }}\n" for i in range(3)})
    root = _write(tmp_path, files)
    assert Headrace(str(root)).reach_language == "go"
    assert RuleUI(str(root)).load_config()["naming"] == NamingChecker.default_naming("go")


# Python's built-in limits, asked of the product (design A: each family has its own)
IN_EFFECT = {key: limit("python", key) for key in (FILE, FUNCTION, CLASS)}


def test_the_size_limits_are_those_in_effect(tmp_path):
    """Without a rules file the checks use the built-in limits of the file's family; the fallback showed strict's
    (300 / 30 / 15), so the preview page showed limits the checks do not use (the lead's ruling 3 on designer10-fallback).
    load_config answers no size, and nothing written from it holds one (design A). Mutant: strict's limits"""
    from headrace import Headrace
    root = _write(tmp_path, {"pyproject.toml": "", "app/a.py": "def run():\n    return 1\n"})
    in_effect = {key: Headrace(str(root)).thresholds[key] for key in IN_EFFECT}
    assert in_effect == IN_EFFECT
    ui = RuleUI(str(root))
    assert "size" not in ui.load_config()
    page = ui.generate_html()
    assert all(f'<td id="size_{key}">{value}</td>' in page for key, value in IN_EFFECT.items()), page
    assert not (root / ".headrace").exists()
    assert ui.update_config({"naming": {"functions": "snake_case"}}) is True
    import yaml
    # written as init writes them: no built-in limit (design A; rule S2 of the design of 2026-12-04)
    assert "size" not in yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))


INFERRED_NOTE = ("No rules file: the naming shown is the default styles of {language}. A first headrace init writes the "
                 "styles the project's own names use instead; a rules file written from here (update_config, "
                 "apply_template) keeps the styles shown, and init does not infer them again.")
_CAMEL = "".join(f"int {name}() {{ return 1; }}\n" for name in ("loadItems", "saveItems", "readConfig", "writeConfig",
                                                               "parseLine", "formatLine"))


def _note_in(page: str) -> list:
    import html
    return [language for language in ("C++", "R") if INFERRED_NOTE.format(language=language) in html.unescape(page)]


def test_the_page_of_a_cpp_or_r_project_says_that_init_infers_the_naming(tmp_path):
    """The naming a first init writes in a C++ or R project is inferred from the project's own names (the C++ and R
    inference reads every file of the language: measured, it costs a read of the language's files, up to 1.2 s on
    the reference copies). The fallback keeps the language's defaults and the page says so (the lead's ruling 2 on
    designer10-fallback). Mutant: the note left out, or given for every language"""
    cpp = _write(tmp_path / "cpp", {"CMakeLists.txt": "", "src/own.cpp": _CAMEL})
    r = _write(tmp_path / "r", {"DESCRIPTION": "Package: x\n", "R/a.R": "loadItems <- function() 1\n"})
    go = _write(tmp_path / "go", {"go.mod": "module x\n", "a.go": "package a\n"})
    assert _note_in(RuleUI(str(cpp)).generate_html()) == ["C++"]
    assert _note_in(RuleUI(str(r)).generate_html()) == ["R"]
    assert _note_in(RuleUI(str(go)).generate_html()) == []
    _write(cpp, {".headrace/rules.yaml": "naming:\n  functions: camelCase\n"})
    assert _note_in(RuleUI(str(cpp)).generate_html()) == []  # a rules file: what is shown is the project's


FAMILY_NOTE = ("The family file .headrace/rules.go.yaml sets values of its own, shown here; update_config, export_config "
               "and apply_template write the shared rules file .headrace/rules.yaml.")


def test_the_page_shows_what_a_family_file_sets_and_says_so(tmp_path):
    """Only a family file (rules.go.yaml: 800 / 70, functions camelCase), no shared rules file: every Go file is
    checked with 800 / 70 and camelCase, so the page shows them, composed by config_path_rules.rules_for_path, and
    says in one sentence that the family file sets them; load_config, from which update_config, export_config and
    apply_template start, stays the shared level (the lead's ruling 8 on the review of followups-1130)"""
    import html
    from headrace import Headrace
    root = _write(tmp_path, {"go.mod": "module x\n\ngo 1.22\n", "pkg/a.go": "package pkg\n\nfunc Run() int { return 1 }\n",
                             ".headrace/rules.go.yaml": "naming:\n  functions: camelCase\nsize:\n  max_file_lines: 800\n"
                                                      "  max_function_lines: 70\n"})
    sizes = Headrace(str(root))._checker.file_sizes.for_path("pkg/a.go")[0]
    assert (sizes.max_file_lines, sizes.max_function_lines) == (800, 70)  # what the check uses
    page = RuleUI(str(root)).generate_html()
    cells = dict(re.findall(r'<td id="(\w+)">([^<]*)</td>', page))
    assert (cells["size_max_file_lines"], cells["size_max_function_lines"], cells["size_max_class_methods"]) == (
        "800", "70", str(limit("go", CLASS)))
    assert (cells["naming_functions"], cells["naming_classes"]) == ("camelCase", "MixedCaps")
    assert FAMILY_NOTE in html.unescape(page)
    assert RuleUI(str(root)).load_config() == {"naming": NamingChecker.default_naming("go")}
    plain = _write(tmp_path / "plain", {"go.mod": "module x\n", "a.go": "package a\n"})
    assert "family file" not in RuleUI(str(plain)).generate_html()


def _in_effect(root) -> tuple:
    """What a check uses for a Go file: the normalized rules composed for it (ConfigManager, rules_for_path)"""
    from headrace.config import ConfigManager
    from headrace.config_path_rules import rules_for_path
    from headrace.checkers.size import SizeChecker
    rules = rules_for_path(ConfigManager(str(root), language="go").config, "pkg/a.go", "go", "go", None).rules
    sizes = SizeChecker(rules.get("size") or {}, "go")  # Go's built-in limits under what is written (design A)
    return sizes.max_file_lines, sizes.max_function_lines, rules["naming"]["functions"]


@pytest.mark.parametrize("family_file, expected, noted", [
    # the reviewer's three values the loader does not accept: none is in effect, so none is shown and nothing is "its own"
    ("size:\n  max_file_lines: -5\n  max_function_lines: abc\nnaming:\n  functions: camelCas\n",
     (str(limit("go")), str(limit("go", FUNCTION)), "MixedCaps"), False),
    # one accepted value beside them: the family file is refused (design K1, line A1), so none is the family's
    ("size:\n  max_file_lines: 800\n  max_function_lines: abc\nnaming:\n  functions: camelCas\n",
     (str(limit("go")), str(limit("go", FUNCTION)), "MixedCaps"), False),
], ids=["all-wrong", "one-right"])
def test_the_page_shows_a_family_file_s_values_only_as_the_checks_take_them(tmp_path, family_file, expected, noted):
    """The page shows what is in effect, the family file's values as the loader normalizes them (the lead's ruling 1
    on the second look at followups-1130). Mutant: the family file's mapping as written"""
    import html
    root = _write(tmp_path, {"go.mod": "module x\n\ngo 1.22\n", "pkg/a.go": "package pkg\n\nfunc Run() int { return 1 }\n",
                             ".headrace/rules.go.yaml": family_file})
    assert tuple(str(value) for value in _in_effect(root)) == expected  # the oracle: what the check uses
    page = RuleUI(str(root)).generate_html()
    cells = dict(re.findall(r'<td id="(\w+)">([^<]*)</td>', page))
    assert (cells["size_max_file_lines"], cells["size_max_function_lines"], cells["naming_functions"]) == expected
    assert (FAMILY_NOTE in html.unescape(page)) is noted
