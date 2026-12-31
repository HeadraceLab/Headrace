"""A right value written where it is not read (the designer's letter 6 (b) of 2026-12-22, after the lead's ruling on
finding k1a1-8 of the look at line A1). A `languages` entry whose name is no family (a reserved or an unknown name) is
not read, an error of `headrace rules check`, and the file stays in force, as on main and as CONFIG.md says: a name a
later version may know is protected by the promise of a newer format. A key of the shared rules written in family rules (a
family file or a `languages` entry) refuses the file that holds it, whatever its value (his letter 3 (b) of
2026-12-23): the rules the person
meant there do not apply, which is the loosening his principle forbids. This moves against main, measured and
announced."""

import json

import pytest

from conformance.entry_calls import cli

FAMILIES = ("python, js = JavaScript + TypeScript, go, jvm = Java + Kotlin, rust, php, csharp, swift, cpp, r")
# the files, and rules check's line as main gives it
NOT_READ = {
    "a reserved name under languages": (
        {".headrace/rules.yaml": "size:\n  max_file_lines: 3\nlanguages:\n  javascript:\n    size:\n"
                                 "      max_file_lines: 300\n"},
        "error: rules file .headrace/rules.yaml: languages.javascript is reserved, not read (JavaScript belongs to the "
        "family js = JavaScript + TypeScript; use js)"),
    "an unknown name under languages": (
        {".headrace/rules.yaml": "size:\n  max_file_lines: 3\nlanguages:\n  cobol:\n    size:\n"
                                 "      max_file_lines: 300\n"},
        f"error: rules file .headrace/rules.yaml: languages.cobol is not a language family, ignored (the families: "
        f"{FAMILIES})"),
}
# the files, the file refused and the start of the reason rules check and the result give
REFUSED = {
    "a shared-only section in a family file": (
        {".headrace/rules.yaml": "size:\n  max_file_lines: 3\n",
         ".headrace/rules.python.yaml": "layers:\n  - name: views\n    pattern: src/**\n"},
        ".headrace/rules.python.yaml", "layers at line 1 is "),
    "a shared-only key in a languages entry": (
        {".headrace/rules.yaml": "size:\n  max_file_lines: 3\nlanguages:\n  python:\n    dependency_cycles:\n"
                                 "      layers: true\n"},
        ".headrace/rules.yaml", "languages.python.dependency_cycles.layers at line 6 is true, "),
}
REFUSAL = "rules file cannot be loaded: "  # structural: no claim of effect (k1a3d-1)


def _project(root, files):
    for name, text in {"app.py": "def f():\n    a = 1\n    b = 2\n    return a + b\n", **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


@pytest.mark.parametrize("name", sorted(NOT_READ))
def test_rules_check_says_it_is_not_read_as_main_did(tmp_path, name):
    files, line = NOT_READ[name]
    code, out = cli(_project(tmp_path, files), "rules", "check")
    assert code == 1 and line in out.splitlines(), out
    assert "cannot be loaded" not in out, out


@pytest.mark.parametrize("name", sorted(NOT_READ))
def test_the_file_stays_in_force(tmp_path, name):
    """The shared max_file_lines of 3 is the limit in effect: the file loaded"""
    files, _ = NOT_READ[name]
    code, out = cli(_project(tmp_path, files), "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
    assert [v for v in answer["violations"] if v["type"] == "size"], answer["violations"]
    assert answer["thresholds"]["max_file_lines"] == 3, answer["thresholds"]


@pytest.mark.parametrize("name", sorted(REFUSED))
def test_a_shared_key_in_family_rules_refuses_the_file_that_holds_it(tmp_path, name):
    """rules check names the mistake, the file, the place and a right value; the file's Python files fail"""
    files, file, place = REFUSED[name]
    root = _project(tmp_path, files)
    code, out = cli(root, "rules", "check")
    [line] = [line for line in out.splitlines() if line.startswith("error: " + REFUSAL)]
    assert code == 1 and line.startswith(f"error: {REFUSAL}{file} ({place}"), line
    nested = "dependency_cycles" in place  # where the key belongs in the shared rules file (k1a3d-4)
    where = "under dependency_cycles in" if nested else "at the top level of"
    assert line.endswith("which is read in the shared rules only; a right value is nothing here: remove it from the "
                         f"family rules, or write it {where} the shared rules file)"), line
    code, out = cli(root, "check", "app.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    [found] = [v["message"] for v in answer["violations"] if v["type"] == "rules_file"]
    assert f"the rules file {file} cannot be loaded ({place}" in found, found


# The question's example of 2026-12-22, section 6: views may not depend on repositories, written in a family file
EXAMPLE = {
    ".git/HEAD": "",
    ".headrace/rules.yaml": "version: 1\n",
    ".headrace/rules.python.yaml": "layers:\n  - name: views\n    pattern: \"src/views/**\"\n"
                                   "    forbidden_dependencies: [repositories]\n"
                                   "  - name: repositories\n    pattern: \"src/repositories/**\"\n",
    "src/__init__.py": "", "src/views/__init__.py": "", "src/repositories/__init__.py": "",
    "src/views/a.py": "from src.repositories.store import get\n\n\ndef show():\n    return get()\n",
    "src/repositories/store.py": "def get():\n    return 1\n",
}
# The note the designer asked to be mended: it named a layers section in effect that was not
FALSE_NOTE = "the layers section in effect is that of the built-in defaults"


def test_the_question_s_example_fails_and_says_what_is_true(tmp_path):
    """The import of a forbidden layer no longer passes; and nothing says that the built-in layers are in effect: the
    family file's layers are not read (the refusal), no layers are configured and the layer check is off (rules
    check's info line, the result's note)"""
    root = _project(tmp_path, EXAMPLE)
    code, out = cli(root, "rules", "check")
    assert code == 1 and FALSE_NOTE not in out, out
    assert [line for line in out.splitlines() if line.startswith(f"error: {REFUSAL}.headrace/rules.python.yaml (layers "
                                                                 "at line 1 is ") and "read in the shared rules only" in line], out
    assert "info: the layer dependency check is off because no layers are configured" in out.splitlines(), out
    code, out = cli(root, "check", "src/views/a.py", "--format", "json")
    answer = json.loads(out)
    assert (code, answer["go_ahead"], answer["risk_score"]) == (1, False, 100), answer
    assert "layer dependencies (no layers configured)" in answer["skipped_checks"], answer["skipped_checks"]
    assert not [note for note in answer["skipped_checks"] if FALSE_NOTE in note], answer["skipped_checks"]


def test_the_twin_the_same_layers_in_the_shared_file_find_the_import(tmp_path):
    files = dict(EXAMPLE)
    files[".headrace/rules.yaml"] = "version: 1\n" + files.pop(".headrace/rules.python.yaml")
    root = _project(tmp_path, files)
    code, out = cli(root, "check", "src/views/a.py", "--format", "json")
    answer = json.loads(out)
    assert [v for v in answer["violations"] if v["type"] == "dependency"], answer["violations"]
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
