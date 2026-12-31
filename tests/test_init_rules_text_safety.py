"""Text from the project in the rules file headrace init writes (rework R2-1 of 2026-11-13): file and directory names
and module names reach the comments of the rules file (the naming.override_bases note of A9.15, the sub-project and
left-out notes, the no-layers note of D4) only through cli_init.rules_comment, which writes control characters and the
line breaks of YAML as visible escapes and starts every physical line with '#'; they reach its values only through
the YAML writer (rule_ui.dump_rules_yaml, which RuleUI.save_config uses too). A hostile name never adds a key or changes a value."""
from pathlib import Path

import pytest
import yaml

from headrace.cli_init import init_project, rules_comment
from headrace.rule_ui import dump_rules_yaml

# The reviewer's file name (review of batch 2, lens 2, L2-1): on the base of the rework it added an exemptions entry
# that left every file unchecked
INJECTED = 'a\nexemptions: [{pattern: "**", reason: x}]\nzz:\n#.py'
# Names that hold a line break of YAML, a control character, '#', a quote or a non-ASCII character
HOSTILE = [INJECTED, "a\nscope: [zz]\n#.py", "b\rc.py", "b\tc.py", "b\x01c.py", "b\x7fc.py", "b\x85c.py",
           "b\u2028c.py", "b\u2029c.py", "b#c.py", "b'c.py", 'b"c.py', "bé\u6f22c.py", "b\\nc.py"]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _init(root: Path, capsys) -> tuple:
    assert init_project(root) == 0
    out = capsys.readouterr().out
    return (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"), out


def _data_lines(text: str) -> list:
    """The physical lines of text, as YAML splits them, that are not comments"""
    for brk in ("\r\n", "\r", "\x85", "\u2028", "\u2029"):
        text = text.replace(brk, "\n")
    return [line for line in text.split("\n") if not line.lstrip().startswith("#")]


# ---------- the one function that writes comments ----------

@pytest.mark.parametrize("value, shown", [
    ("a\nb", "a\\nb"), ("a\rb", "a\\rb"), ("a\tb", "a\\tb"), ("a\x00b", "a\\x00b"), ("a\x1bb", "a\\x1bb"),
    ("a\x7fb", "a\\x7fb"), ("a\x85b", "a\\x85b"), ("a\x9fb", "a\\x9fb"), ("a\u2028b", "a\\u2028b"),
    ("a\u2029b", "a\\u2029b"), ("a\udc80b", "a\\udc80b"), ("a\ufeffb", "a\\ufeffb"), ("a\ufffeb", "a\\ufffeb"),
    ("a#b", "a#b"), ("a'b\"c", "a'b\"c"), ("aé\u6f22b", "aé\u6f22b"), ("a\\nb", "a\\\\nb"), ("a\\b", "a\\\\b"),
    ("å", "å"), ("\U0001F600", "\U0001F600"), ("a b", "a b"),
])
def test_a_value_is_written_with_its_control_characters_escaped(value, shown):
    assert rules_comment("# name: {name}", name=value) == f"# name: {shown}\n"


def test_every_physical_line_starts_with_a_hash_and_the_indent():
    text = rules_comment("first {a}\n# second {b}", indent="  ", a="x\ny", b="p\u2028q")
    assert text == "  # first x\\ny\n  # second p\\u2028q\n"
    assert yaml.safe_load("k:\n" + text + "  v: 1\n") == {"k": {"v": 1}}


def test_a_comment_without_values_is_written_as_it_is():
    from headrace.cli_init import NO_LAYERS_COMMENT
    assert rules_comment(NO_LAYERS_COMMENT) == NO_LAYERS_COMMENT


# ---------- the YAML writer of the values ----------

@pytest.mark.parametrize("value", ["src/a\x85b/views/**", "a\nb", "a\u2028b", "a#b", "a'b", 'a"b', "é", "\x85",
                                   "a\x85", "\x85a", "a\tb", "a\x01b"])
def test_a_value_reads_back_as_it_was_written(value):
    rules = {"layers": [{"name": "views", "pattern": value}], "naming": {"files": "snake_case"}}
    assert yaml.safe_load(dump_rules_yaml(rules)) == rules


def test_the_writer_keeps_the_order_and_the_block_style():
    rules = {"layers": [{"name": "views", "pattern": "src/views/**"}], "naming": {"files": "snake_case"}}
    assert dump_rules_yaml(rules) == yaml.safe_dump(rules, sort_keys=False, default_flow_style=False,
                                                    allow_unicode=True)


# ---------- init end to end ----------

BAD_NAME = "def badName():\n    return 1\n"


def _qt_project(root: Path, name: str) -> Path:
    return _write(root, {"pkg/a.py": BAD_NAME, name: "import PyQt5\n"})


@pytest.mark.parametrize("name", HOSTILE)
def test_a_hostile_file_name_in_the_override_bases_note_adds_nothing(tmp_path, capsys, name):
    hostile, _ = _init(_qt_project(tmp_path / "hostile", name), capsys)
    plain, _ = _init(_qt_project(tmp_path / "plain", "gui.py"), capsys)
    assert yaml.safe_load(hostile) == yaml.safe_load(plain)
    assert yaml.safe_load(hostile)["naming"]["override_bases"] == ["Q[A-Z]*"]
    assert "exemptions" not in yaml.safe_load(hostile) and "scope" not in yaml.safe_load(hostile)
    assert _data_lines(hostile) == _data_lines(plain)


def test_the_reviewers_name_is_shown_escaped_and_the_file_stays_checked(tmp_path, capsys):
    from headrace.cli_rules import lint_rules
    from headrace import Headrace
    root = _qt_project(tmp_path, INJECTED)
    text, _ = _init(root, capsys)
    # the name (51 characters) is bounded to the one width of a sentence that quotes the repository (48, ... counted:
    # the designer's answer 3 of 2026-12-23), then written in init's escape: no line break reaches the file
    from headrace.cli_init import shown_name
    from headrace.visible import bounded_names
    assert len(INJECTED) > 48 and "\n" not in shown_name(bounded_names([INJECTED]))
    assert f"  # naming.override_bases lists Q[A-Z]* because {shown_name(bounded_names([INJECTED]))} imports PyQt5:" in text
    # the escaped form pinned by a literal as well (k12q48b-2): the first 45 characters, each line break as \\n, then ...
    assert ('  # naming.override_bases lists Q[A-Z]* because a\\nexemptions: [{pattern: "**", reason: x}]\\nzz... '
            "imports PyQt5:") in text
    assert not [f for f in lint_rules(root) if f["level"] in ("warning", "error")]
    result = Headrace(str(root)).check_file("pkg/a.py")
    assert any("badName" in v.message for v in result.violations)


def _left_out(root: Path, parent: str, sub: str) -> Path:
    """A Python project whose one layer directory, <parent>/api, holds a Go module <sub> beside its Python file: init
    writes layers: [] with the sub-project, left-out and no-layers notes, each naming the directory"""
    files = {f"core/m{i}.py": f"def f{i}():\n    return 1\n" for i in range(1, 6)}
    files.update({f"{parent}/api/handlers.py": "def h():\n    return 1\n",
                  f"{parent}/api/{sub}/go.mod": "module example.com/inv\n\ngo 1.21\n"})
    files.update({f"{parent}/api/{sub}/f{i}.go": f"package inv\n\nfunc F{i}() {{}}\n" for i in range(1, 4)})
    return _write(root, files)


@pytest.mark.parametrize("parent", ["x\ny", "x\nscope: [zz]\n#", "x#y", "x'y", 'x"y', "xé\u6f22y", "x\x85y",
                                    "x\u2028y", "x\ty"])
def test_a_hostile_directory_name_in_the_layer_notes_adds_nothing(tmp_path, capsys, parent):
    hostile, out = _init(_left_out(tmp_path / "hostile", parent, "in\nv"), capsys)
    plain, _ = _init(_left_out(tmp_path / "plain", "web", "inv"), capsys)
    assert yaml.safe_load(hostile) == yaml.safe_load(plain)
    assert yaml.safe_load(hostile)["layers"] == []
    assert _data_lines(hostile) == _data_lines(plain)
    shown = rules_comment("{p}", p=parent)[2:-1]
    assert f"# No layers were inferred (each layer directory found was left out: {shown}/api): the layer" in hostile
    assert f"go {shown}/api/in\\nv" in hostile
    # the step init prints names the directory as the rules file shows it, on one line
    assert f"  - no layers were inferred (each layer directory found was left out: {shown}/api): write" in out


@pytest.mark.parametrize("parent", ["a\x85b", "a\n  override_bases:\nb", "a\noverride_bases:", "a\n\nnaming:\nb",
                                    "a#b", "a'b"])
def test_a_layer_pattern_from_a_hostile_directory_reads_back_as_the_directory(tmp_path, capsys, parent):
    files = {f"src/{parent}/{layer}/m{i}.py": "def f():\n    return 1\n"
             for layer in ("views", "services", "models") for i in (1, 2)}
    files["src/gui.py"] = "import PyQt5\n"
    text, _ = _init(_write(tmp_path, files), capsys)
    rules = yaml.safe_load(text)
    assert sorted(layer["pattern"] for layer in rules["layers"]) == [
        f"src/{parent}/models/**", f"src/{parent}/services/**", f"src/{parent}/views/**"]
    assert rules["naming"]["override_bases"] == ["Q[A-Z]*"]
    # the note stands right above the key in naming, not inside a value
    assert "because src/gui.py imports PyQt5: the methods" in text.split("\n  override_bases:\n")[0].rsplit("\n", 1)[1]


def test_the_python_api_writes_the_values_with_the_same_writer(tmp_path):
    from headrace.rule_ui import RuleUI
    ui = RuleUI(str(tmp_path))
    config = {"layers": [{"name": "views", "pattern": "src/a\x85b/views/**"}], "exemptions": [
        {"pattern": "gen\x85/**", "reason": "x\ny"}]}
    assert ui.save_config(config)
    assert ui.load_config() == config


# ---------- Rework R2-1b: only control characters and line breaks are escaped; a backslash is doubled ----------

@pytest.mark.parametrize("parent", ["sk\u00e5p", "\u6f22\u5b57", "R\u00e4ksm\u00f6rg\u00e5s"])
def test_a_directory_named_in_another_script_reads_as_it_is_called(tmp_path, capsys, parent):
    named, out = _init(_left_out(tmp_path / "named", parent, "inv"), capsys)
    plain, _ = _init(_left_out(tmp_path / "plain", "web", "inv"), capsys)
    assert yaml.safe_load(named) == yaml.safe_load(plain)
    assert _data_lines(named) == _data_lines(plain)
    assert f"# No layers were inferred (each layer directory found was left out: {parent}/api): the layer" in named
    assert f"go {parent}/api/inv" in named
    assert f"left out: {parent}/api): write" in out


def test_a_backslash_in_a_name_cannot_be_read_as_an_escape(tmp_path, capsys):
    hostile, _ = _init(_qt_project(tmp_path / "hostile", "a\\nb.py"), capsys)
    plain, _ = _init(_qt_project(tmp_path / "plain", "gui.py"), capsys)
    assert yaml.safe_load(hostile) == yaml.safe_load(plain)
    assert "because a\\\\nb.py imports PyQt5" in hostile
    # a real line break in a name and a backslash followed by n give different comments
    assert rules_comment("{n}", n="a\nb") != rules_comment("{n}", n="a\\nb")
