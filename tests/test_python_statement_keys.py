"""The keys `import_roots` and `installed_names` as the loader and `headrace rules check` read them (register row C07-5,
step 2): their rows, every value that refuses the rules file, what is accepted, and the warnings.

The refusal is that of every key whose wrong value would loosen the gate: the file cannot be loaded, no file passes, and
the error names the key, its line, the value and a right value."""
import os
from pathlib import Path

import pytest

from _python_statements import Stated, _named, layout_of, rules_text
from conformance.entry_calls import cli
from cycle_projects import write

ROOT = Path(__file__).resolve().parent.parent
NO_LAYERS = "version: 1\nlayers: []\n"
FILES = {".git/HEAD": "", "backend/app/__init__.py": "", "backend/app/x.py": "X = 1\n", "app.py": "Y = 1\n",
         "docs/readme.txt": "words\n", "a file": "", "core/x.py": "Z = 1\n"}
REFUSAL = "rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml ({})"
A_ROOT = "a directory of the project, such as backend, or . for its top"
A_PART = "a mapping of files, a directory, and roots, a list of directories"
A_LIST = "a list of directories, such as [backend]"
NAMES, A_NAME = "a list of first names of imports, such as [redis]", "the first name of an import, such as redis"


def _project(tmp_path, stated: str) -> Path:
    return write(tmp_path / "project", {**FILES, ".headrace/rules.yaml": NO_LAYERS + stated})


def _lines(root, level: str) -> list:
    return [line[len(level) + 2:] for line in "".join(cli(root, "rules", "check")[1:]).splitlines()
            if line.startswith(f"{level}: ")]


def _config(root) -> dict:
    from headrace import Headrace
    return Headrace(str(root)).config


# ---------- the rows ----------

@pytest.mark.parametrize("name, kind", [("import_roots", "import roots"), ("installed_names", "first names")])
def test_each_key_has_its_row(name, kind):
    from headrace.config_keys import LOOSENS, RULES_FILE, SHARED, UNSET, row
    key = row(name)
    assert (key.kind, key.default, key.scope, key.families, key.on_wrong, key.files, key.instructions) == (
        kind, UNSET, SHARED, ("python",), LOOSENS, (RULES_FILE,), "never")
    assert key.doc == "Where Python starts, and which names are installed (`import_roots`, `installed_names`)"


# ---------- what refuses the rules file ----------

REFUSED = {
    "roots a text": ("import_roots: backend\n", f"import_roots at line 3 is 'backend'; a right value is {A_LIST}"),
    "roots a number": ("import_roots: 5\n", f"import_roots at line 3 is 5; a right value is {A_LIST}"),
    "roots a mapping": ("import_roots: {files: backend, roots: [backend]}\n",
                        "import_roots at line 3 is {files: backend, roots: [backend]}; "
                        f"a right value is {A_LIST}"),
    "a root a number": ("import_roots:\n  - 5\n", f"import_roots[1] at line 4 is 5; a right value is {A_ROOT}"),
    "a root empty": ("import_roots:\n  - ''\n", f"import_roots[1] at line 4 is '', which names no directory; a right value is {A_ROOT}"),
    "a root absolute": ("import_roots:\n  - /backend\n",
                        f"import_roots[1] at line 4 is '/backend', which is absolute; a right value is {A_ROOT}"),
    "a root with a drive": ("import_roots:\n  - 'C:backend'\n",
                            f"import_roots[1] at line 4 is 'C:backend', which is absolute; a right value is {A_ROOT}"),
    "a root with a backslash": ("import_roots:\n  - 'backend\\app'\n",
                                "import_roots[1] at line 4 is 'backend\\app', which holds a backslash (write /); "
                                f"a right value is {A_ROOT}"),
    "a root above the top": ("import_roots:\n  - backend/../../other\n",
                             "import_roots[1] at line 4 is 'backend/../../other', which leads above the project; "
                             f"a right value is {A_ROOT}"),
    "a root that is not there": ("import_roots:\n  - backend\n  - src\n",
                                 f"import_roots[2] at line 5 is 'src', which does not exist; a right value is {A_ROOT}"),
    "a root that is a file": ("import_roots:\n  - app.py\n",
                              f"import_roots[1] at line 4 is 'app.py', which is no directory; a right value is {A_ROOT}"),
    "files not there": ("import_roots:\n  - {files: services, roots: [backend]}\n",
                        f"import_roots[1].files at line 4 is 'services', which does not exist; a right value is {A_ROOT}"),
    "a part's root not there": ("import_roots:\n  - {files: backend, roots: [backend, src]}\n",
                                "import_roots[1].roots[2] at line 4 is 'src', which does not exist; "
                                f"a right value is {A_ROOT}"),
    "a part without files": ("import_roots:\n  - {roots: [backend]}\n",
                             f"import_roots[1] at line 4 is {{roots: [backend]}}, which has no files; a right value is {A_PART}"),
    "a part without roots": ("import_roots:\n  - {files: backend}\n",
                             f"import_roots[1] at line 4 is {{files: backend}}, which has no roots; a right value is {A_PART}"),
    "a part's roots null": ("import_roots:\n  - {files: backend, roots: null}\n",
                            "import_roots[1] at line 4 is {files: backend, roots: null}, which has no roots; "
                            f"a right value is {A_PART}"),
    "a part's roots empty": ("import_roots:\n  - {files: backend, roots: []}\n",
                             f"import_roots[1] at line 4 is {{files: backend, roots: []}}, which has no roots; a right value is {A_PART}"),
    "a part's roots a text": ("import_roots:\n  - {files: backend, roots: backend}\n",
                              f"import_roots[1].roots at line 4 is 'backend'; a right value is {A_LIST}"),
    "a third key": ("import_roots:\n  - {files: backend, roots: [backend], names: [redis]}\n",
                    "import_roots[1] at line 4 is {files: backend, names: [redis], roots: [backend]}, "
                    f"which holds the key 'names' too; a right value is {A_PART}"),
    "two parts of one directory": (
        "import_roots:\n  - {files: backend, roots: [backend]}\n  - {files: backend/, roots: [backend]}\n",
        "import_roots[2].files at line 5 is 'backend/', which another part names too (import_roots[1]); "
        "a right value is a directory that no other part names"),
    "names a text": ("installed_names: redis\n", f"installed_names at line 3 is 'redis'; a right value is {NAMES}"),
    "a name a number": ("installed_names:\n  - 5\n", f"installed_names[1] at line 4 is 5; a right value is {A_NAME}"),
    "a name with a dot": ("installed_names:\n  - redis\n  - google.cloud\n",
                          "installed_names[2] at line 5 is 'google.cloud', which is no first name of an import; "
                          "a right value is google"),
    "a name with a hyphen": ("installed_names:\n  - my-lib\n",
                             "installed_names[1] at line 4 is 'my-lib', which is no first name of an import; "
                             f"a right value is {A_NAME}"),
    "a name with a blank": ("installed_names:\n  - 'redis '\n",
                            "installed_names[1] at line 4 is 'redis ', which is no first name of an import; "
                            f"a right value is {A_NAME}"),
    "a name with a digit in front": ("installed_names:\n  - 2to3\n",
                                     "installed_names[1] at line 4 is '2to3', which is no first name of an import; "
                                     f"a right value is {A_NAME}"),
    "a name empty": ("installed_names:\n  - ''\n",
                     f"installed_names[1] at line 4 is '', which is no first name of an import; a right value is {A_NAME}"),
}


@pytest.mark.parametrize("stated, reason", REFUSED.values(), ids=REFUSED)
def test_a_wrong_value_refuses_the_rules_file(tmp_path, stated, reason):
    root = _project(tmp_path, stated)
    assert REFUSAL.format(reason) in _lines(root, "error")
    code, out = cli(root, "check", ".", "--plain")
    assert code == 1 and "the rules file .headrace/rules.yaml cannot be loaded" in out


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="the user may search every directory")
def test_a_root_that_cannot_be_looked_up_refuses_with_the_reason(tmp_path):
    root = _project(tmp_path, "import_roots:\n  - shut/in\n")
    (root / "shut" / "in").mkdir(parents=True)
    (root / "shut").chmod(0)
    try:
        said = [line for line in _lines(root, "error") if "import_roots[1]" in line]
    finally:
        (root / "shut").chmod(0o755)
    assert len(said) == 1 and "which cannot be looked up: " in said[0] and "shut" in said[0].split("looked up: ")[1]
    assert "does not exist" not in said[0]


@pytest.mark.parametrize("text", ["import_roots: ['.']\n", "installed_names: [redis]\n"])
def test_either_key_in_family_rules_refuses_them(tmp_path, text):
    root = _project(tmp_path, "")
    write(root, {".headrace/rules.python.yaml": text})
    name = text.partition(":")[0]
    assert any("rules.python.yaml" in line and name in line and "shared rules only" in line for line in _lines(root, "error"))


def test_a_refused_file_states_nothing(tmp_path):
    """One right root beside one wrong name: nothing of the statement is in use"""
    root = _project(tmp_path, "import_roots: [backend]\ninstalled_names: [a-b]\n")
    assert not {"import_roots", "installed_names"} & set(_config(root))


# ---------- what is accepted, and as what ----------

@pytest.mark.parametrize("stated, roots, names", [
    ("", None, None), ("import_roots: null\ninstalled_names: null\n", None, None),
    ("import_roots: []\ninstalled_names: []\n", None, None),
    ("import_roots: ['.']\n", [""], None), ("import_roots: [./backend/]\n", ["backend"], None),
    ("import_roots: [backend, backend/, ./backend]\n", ["backend"], None),
    ("import_roots: [core, backend]\n", ["core", "backend"], None),
    ("import_roots:\n  - {files: backend/, roots: [backend, .]}\n", [{"files": "backend", "roots": ["backend", ""]}], None),
    ("import_roots:\n  - {files: '.', roots: [backend]}\n", [{"files": "", "roots": ["backend"]}], None),
    ("import_roots:\n  - {files: backend, roots: [backend], x-why: ours, .note: 1}\n",
     [{"files": "backend", "roots": ["backend"]}], None),
    ("installed_names: [redis, celery, redis]\n", None, ["redis", "celery"]),
    ("installed_names: [json]\n", None, ["json"]),
], ids=["nothing", "null", "empty", "top", "written-longer", "three-times", "order-kept", "a-part", "the-whole-as-a-part",
        "own-keys-in-a-part", "names", "standard-library"])
def test_what_is_accepted_is_read_as_this(tmp_path, stated, roots, names):
    root = _project(tmp_path, stated)
    assert [line for line in _lines(root, "error") if "rules file" in line] == []
    config = _config(root)
    assert (config.get("import_roots"), config.get("installed_names")) == (roots, names)


# ---------- the warnings of rules check ----------

def _warned(root) -> list:
    return [line for line in _lines(root, "warning") if line.startswith(("import_roots", "installed_names"))]


@pytest.mark.parametrize("stated, warned", [
    ("import_roots: [backend, backend/]\n", ["import_roots names 'backend' more than once: it counts once"]),
    ("installed_names: [redis, redis]\n", ["installed_names names 'redis' more than once: it counts once"]),
    ("import_roots:\n  - {files: backend, roots: [backend, backend]}\n",
     ["import_roots names 'backend' more than once: it counts once"]),
    ("import_roots: [docs]\n", ["import_roots 'docs' holds no scanned Python file: no import is read from it"]),
    ("installed_names: [json]\n",
     ["installed_names 'json' has no effect: it is a module of the standard library, which no import takes for a file of the project"]),
    ("installed_names: [app]\n",
     ["installed_names 'app' has no effect: app.py is a module of the project, and no root is stated"]),
    ("import_roots: [core]\ninstalled_names: [core]\n",
     ["installed_names 'core' has no effect for some files: core/__init__.py is a package of the project, and no stated root holds them"]),
    ("import_roots: [backend]\ninstalled_names: [app]\n",
     ["installed_names 'app' has no effect for some files: backend/app is a package of the project directly under the stated root backend"]),
    ("import_roots: [backend]\ninstalled_names: [redis]\n", []),
], ids=["a-root-twice", "a-name-twice", "twice-in-a-part", "no-python-file", "standard-library", "no-root-a-module",
        "no-root-of-some-files-a-package", "a-package-under-a-root", "nothing-to-say"])
def test_rules_check_warns_of_an_entry_that_does_nothing(tmp_path, stated, warned):
    root = _project(tmp_path, stated)
    if "core" in stated:
        write(root, {"core/__init__.py": ""})
    assert _warned(root) == warned
    assert not [line for line in _lines(root, "error") if "rules file" in line]


def test_an_entry_that_takes_nothing_away_has_no_line_in_a_check(tmp_path):
    root = write(_project(tmp_path, "installed_names: [json, redis]\nimport_roots: [docs]\n"),
                 {"core/y.py": "import json\nimport redis\n\nW = (json, redis)\n"})
    out = cli(root, "check", ".", "--plain")[1]
    assert "installed_names" not in out and "import_roots" not in out


# ---------- the schema ----------

@pytest.mark.parametrize("value", [
    [], ["."], ["./"], [".", "."], [5], [""], ["/x"], ["C:x"], ["a\\b"], [".."], ["../x"], [["."]], {"files": ".", "roots": ["."]},
    [{"files": ".", "roots": ["."]}], [{"files": ".", "roots": ["."], "x-why": 1}], [{"files": ".", "roots": ["."], "zz": 1}],
    [{"files": "."}], [{"roots": ["."]}], [{"files": ".", "roots": []}], [{"files": ".", "roots": None}],
    [{"files": None, "roots": ["."]}], [{"files": ".", "roots": "."}], [{"files": ".", "roots": [5]}]], ids=repr)
def test_the_schema_refuses_the_roots_the_loader_refuses(tmp_path, value):
    from test_config_schema_probes import assert_agree
    assert_agree(tmp_path, "import_roots", value, "rules.yaml")


@pytest.mark.parametrize("value", [[], ["redis"], ["_a1"], ["\u00e9t\u00e9"], ["a.b"], ["a-b"], ["1a"], [" a"], ["a "], ["a\n"], [""],
                                   [1], [None], {"a": 1}], ids=ascii)
def test_the_schema_refuses_the_names_the_loader_refuses(tmp_path, value):
    from test_config_schema_probes import assert_agree
    assert_agree(tmp_path, "installed_names", value, "rules.yaml")


# ---------- the documents ----------

def test_config_md_has_the_section_between_its_neighbours():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    heading = "### Where Python starts, and which names are installed (`import_roots`, `installed_names`)\n"
    assert text.index("### Determining the target layer\n") < text.index(heading) < text.index(
        "### Paths written in the project's files\n")
    section = text[text.index(heading):text.index("### Paths written in the project's files\n")]
    for sentence in ("a false installed name or a wrong root can turn a finding into a pass",
                     "`forbidden_packages` does not read either key",
                     "at a commit the line speaks of the changed files alone",
                     "This is an interim", "Two services that each have an `app/` are stated as parts",
                     "A root is accepted when it is on the disk and not in the index",
                     "any other key in a part refuses the rules file, while an unknown key at a level of the rules file is "
                     "a warning only"):
        assert sentence in section, sentence


def test_the_statements_are_those_of_the_study():
    from _python_statements import M, STUDY, Z
    assert (len(STUDY), len(Z), len(M)) == (76, 10, 9)
    turns = [(stated.main, stated.due) for stated in STUDY.values()]
    assert {turn: turns.count(turn) for turn in set(turns)} == {(0, 1): 31, (1, 0): 5, (1, 1): 20, (0, 0): 20}
    assert isinstance(STUDY[_named("a1")], Stated) and "import_roots" in rules_text(layout_of(_named("a1")).files[
        ".headrace/rules.yaml"], ("backend",))
