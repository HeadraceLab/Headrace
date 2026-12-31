"""naming.override_bases, A9.15 of the lead: init and generate_rules propose the key from a built-in table of
imports, with the rework R2-5 of the review (its surviving mutants concern this proposal).

Split out of tests/test_naming_override_bases.py.
"""
import pytest


from _naming_override_bases import _config_md


# ---------- A9.15: init and generate_rules propose the key from a built-in table of imports ----------

def _project(tmp_path, files: dict, rules=None):
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    if rules is not None:
        (tmp_path / ".headrace").mkdir(exist_ok=True)
        (tmp_path / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    return tmp_path


def _generated(tmp_path, files: dict, rules=None) -> dict:
    from headrace import Headrace
    return Headrace(str(_project(tmp_path, files, rules))).generate_rules()


PLAIN = {"app/main.py": "import os\n\n\ndef run():\n    return os.getcwd()\n", "app/util.py": "X = 1\n"}
QT_NOTE = ("naming.override_bases lists Q[A-Z]* because app/qt/core.py imports PyQt6: the methods of a class with a "
           "base that matches it are not name-checked, since the API of the base fixes their names (CONFIG.md, section 3)")


def test_the_table():
    from headrace.config_override_bases import OVERRIDE_BASES_TABLE
    assert OVERRIDE_BASES_TABLE == (("PyQt5", "Q[A-Z]*"), ("PyQt6", "Q[A-Z]*"), ("PySide2", "Q[A-Z]*"),
                                    ("PySide6", "Q[A-Z]*"), ("qtpy", "Q[A-Z]*"), ("twisted", "twisted.*"))


def test_a_qt_import_proposes_the_key_with_its_note(tmp_path):
    rules = _generated(tmp_path, dict(PLAIN, **{"app/qt/core.py": "from PyQt6.QtCore import *\n"}))
    assert rules["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert rules["notes"][-1] == QT_NOTE
    assert list(rules)[-1] == "notes"


@pytest.mark.parametrize("line, module", [
    ("import PyQt5.QtWidgets\n", "PyQt5"), ("from PyQt5 import QtWidgets\n", "PyQt5"),
    ("import PySide2\n", "PySide2"), ("from PySide6.QtWidgets import QWidget as W\n", "PySide6"),
    ("from qtpy.QtCore import Qt\n", "qtpy"), ("import os, PyQt6.QtGui as gui\n", "PyQt6"),
    ("try:\n    from PyQt6 import sip\nexcept ImportError:\n    sip = None\n", "PyQt6"),
    ("def load():\n    import PyQt6\n    return PyQt6\n", "PyQt6"),
])
def test_every_form_of_import_counts(tmp_path, line, module):
    rules = _generated(tmp_path, dict(PLAIN, **{"app/gui.py": line}))
    assert rules["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert f"because app/gui.py imports {module}:" in rules["notes"][-1]


def test_twisted_proposes_its_own_pattern(tmp_path):
    rules = _generated(tmp_path, dict(PLAIN, **{"app/net.py": "from twisted.internet import protocol\n"}))
    assert rules["naming"]["override_bases"] == ["twisted.*"]
    assert rules["notes"][-1].startswith("naming.override_bases lists twisted.* because app/net.py imports twisted:")


def test_both_frameworks_give_both_patterns_in_table_order(tmp_path):
    rules = _generated(tmp_path, dict(PLAIN, **{"a/net.py": "import twisted\n", "b/gui.py": "import qtpy\n",
                                                "c/gui.py": "import PyQt5\n"}))
    assert rules["naming"]["override_bases"] == ["Q[A-Z]*", "twisted.*"]
    assert [note.split(":")[0] for note in rules["notes"] if note.startswith("naming.override_bases")] == [
        "naming.override_bases lists Q[A-Z]* because b/gui.py imports qtpy",
        "naming.override_bases lists twisted.* because a/net.py imports twisted"]


@pytest.mark.parametrize("text", [
    "# from PyQt6 import QtCore\n", "NOTE = 'import PyQt6'\n", "import PyQt6x\n", "from .PyQt6 import core\n",
    "from . import twisted\n", "import twistedish\n", "from mypkg.PyQt6 import core\n",
])
def test_no_table_import_proposes_nothing(tmp_path, text):
    plain = _generated(tmp_path / "plain", PLAIN)
    rules = _generated(tmp_path / "other", dict(PLAIN, **{"app/gui.py": text}))
    assert "override_bases" not in rules["naming"]
    assert rules["notes"] == plain["notes"]


def test_a_rules_file_that_sets_the_key_keeps_it(tmp_path):
    rules = _generated(tmp_path, dict(PLAIN, **{"app/gui.py": "import PyQt6\n"}),
                       rules="naming:\n  override_bases: 'My*'\n")
    assert rules["naming"]["override_bases"] == "My*"
    assert not [note for note in rules["notes"] if "override_bases" in note]


def test_files_out_of_scope_or_ignored_by_git_do_not_count(tmp_path):
    rules = _generated(tmp_path, dict(PLAIN, **{"tools/gui.py": "import PyQt6\n", ".gitignore": "build/\n",
                                                "build/gen.py": "import twisted\n"}),
                       rules="scope: ['app/**']\n")
    assert "override_bases" not in rules["naming"]


def test_a_project_without_python_files_proposes_nothing(tmp_path):
    from headrace import Headrace
    _project(tmp_path, {"package.json": "{}\n", "src/a.ts": "export const a = 1;\n",
                        "src/b.ts": "// import PyQt6\nexport const b = 2;\n"})
    assert "override_bases" not in Headrace(str(tmp_path)).generate_rules()["naming"]


# Rework R2-2: the Python files of a project whose first language is not Python are scanned and read the key (ruling
# 4), so they propose it too
JS_WITH_A_QT_TOOL = dict({f"src/m{i}.js": f"export const a{i} = 1;\n" for i in range(1, 6)}, **{
    "package.json": '{"name": "x"}\n',
    "tools/ui.py": "from PyQt5.QtWidgets import QWidget\n\n\nclass W(QWidget):\n    def paintEvent(self, e):\n"
                   "        return 1\n"})


@pytest.mark.parametrize("files", [JS_WITH_A_QT_TOOL, dict(
    {"go.mod": "module example.com/x\n\ngo 1.21\n"},
    **{f"pkg/f{i}.go": f"package pkg\n\nfunc F{i}() {{}}\n" for i in range(1, 6)},
    **{"tools/ui.py": JS_WITH_A_QT_TOOL["tools/ui.py"]})], ids=["javascript", "go"])
def test_the_python_files_of_a_project_of_another_language_propose_the_key(tmp_path, files):
    from headrace import Headrace
    _project(tmp_path, files)
    guard = Headrace(str(tmp_path))
    assert "python" not in guard.languages
    rules = guard.generate_rules()
    assert rules["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert rules["notes"][-1] == QT_NOTE.replace("app/qt/core.py", "tools/ui.py").replace("PyQt6", "PyQt5")


def test_init_on_such_a_project_writes_the_key_and_the_tool_passes(tmp_path, capsys):
    import yaml
    from headrace import Headrace
    from headrace.cli_init import init_project
    _project(tmp_path, JS_WITH_A_QT_TOOL)
    assert init_project(tmp_path) == 0
    assert yaml.safe_load((tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))["naming"][
        "override_bases"] == ["Q[A-Z]*"]
    found = Headrace(str(tmp_path)).check_file("tools/ui.py").violations
    assert not [v for v in found if "paintEvent" in v.message]


def test_init_writes_the_key_with_its_note(tmp_path, capsys):
    import yaml
    from headrace.cli_init import init_project
    from headrace.cli_rules import lint_rules
    _project(tmp_path, dict(PLAIN, **{"app/qt/core.py": "from PyQt6.QtCore import *\n"}))
    assert init_project(tmp_path) == 0
    text = (tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert f"  # {QT_NOTE}\n  override_bases:\n  - Q[A-Z]*\n" in text
    assert yaml.safe_load(text)["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert not [f for f in lint_rules(tmp_path) if f["level"] in ("warning", "error")
                and "override_bases" in f["message"]]


def test_init_never_changes_an_existing_rules_file(tmp_path, capsys):
    from headrace.cli_init import init_project
    _project(tmp_path, dict(PLAIN, **{"app/gui.py": "import PyQt6\n"}), rules="naming:\n  ignore: ['x']\n")
    assert init_project(tmp_path) == 0
    assert (tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8") == "naming:\n  ignore: ['x']\n"


def test_init_without_a_table_import_writes_what_it_wrote_before(tmp_path, capsys):
    from headrace.cli_init import init_project
    _project(tmp_path, PLAIN)
    assert init_project(tmp_path) == 0
    text = (tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "override_bases" not in text


def test_config_md_documents_the_table():
    assert ("When the project's Python files import `PyQt5`, `PyQt6`, `PySide2`, `PySide6`, or `qtpy`, `headrace init` and "
            "the MCP tool `generate_rules` write `override_bases: [\"Q[A-Z]*\"]`, and `twisted.*` when they import "
            "`twisted`") in _config_md()


def test_config_md_section_1_names_the_key():
    """The integrator of batch 2 (A9's acceptance note): CONFIG.md section 1 names naming.override_bases in the
    error table (its items that are not strings are discarded, as naming.ignore's) and in the rules check warnings
    (an empty pattern or one with `/`)"""
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    section = text.split("\n## 1", 1)[1].split("\n## 2", 1)[0]
    assert "in a `naming.ignore`, `naming.override_bases`, or `duplication.ignore` list" in section
    assert ("a `naming.override_bases` pattern that is empty or contains `/` (it never matches a base class)"
            in section)


def test_config_md_says_python_files_of_any_project_count():
    assert "The Python files of a project of any language count: they are scanned and read the key." in _config_md()


# ---------- Rework R2-5: the surviving mutants of the review (lens 2, L2-5) ----------

def test_a_file_ignored_by_git_does_not_count_even_within_the_scope(tmp_path):
    # (not a directory the scan skips by its name, such as build/, so that only the .gitignore leaves it out)
    rules = _generated(tmp_path, dict(PLAIN, **{".gitignore": "stubs/\n", "stubs/gen.py": "import twisted\n"}))
    assert "twisted.*" in _generated(tmp_path / "unignored", dict(PLAIN, **{"stubs/gen.py": "import twisted\n"}))[
        "naming"]["override_bases"]
    assert "override_bases" not in rules["naming"]
    assert not [note for note in rules["notes"] if "override_bases" in note]


def test_init_writes_only_the_override_bases_notes_above_the_key(tmp_path, capsys):
    from headrace.cli_init import NO_LAYERS_COMMENT, init_project
    from headrace.config_infer import NO_LAYERS_INFERRED_NOTE
    _project(tmp_path, dict(PLAIN, **{"app/gui.py": "import PyQt5\n"}))
    assert init_project(tmp_path) == 0
    text = (tmp_path / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    above = text.split("\n  override_bases:\n")[0].split("\nnaming:\n")[1].splitlines()
    assert [line for line in above if line.lstrip().startswith("#")] == [
        "  # " + QT_NOTE.replace("app/qt/core.py", "app/gui.py").replace("PyQt6", "PyQt5")]
    # Since A7 (layers_from auto, the default) the no-layers comment of this small project names the graph's decline
    # as well; the notes of generate_rules stay out of the file
    assert text.count("\n# No layers were inferred (") == 1 and NO_LAYERS_COMMENT.split("(")[0] in text
    assert NO_LAYERS_INFERRED_NOTE not in text and "no layers were inferred:" not in text
