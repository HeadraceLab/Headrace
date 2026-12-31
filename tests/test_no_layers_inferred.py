"""Rule inference says so when it found no layer (decision D4 of the designer's round of 2026-11-12): generate_rules (Python
API and MCP tool) returns notes, headrace init replaces its "review the layers" step and comments the empty list, and
headrace rules check says that the layer dependency check is off."""
import sys
from pathlib import Path

import pytest
import yaml

from headrace import Headrace
from headrace.cli import main
from headrace.tools.refactor_tools import GenerateRulesTool

NO_LAYER_NOTE = ("no layers were inferred: no directory carries a name the inference knows (such as views, services, "
                 "repositories, or models), so the layer dependency check stays off until layers are written in the "
                 "rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")
# The pointer the note gains in layers_from names (design A7 of 2026-11-13, ruling 12)
POINTER = ('; generate_rules with layers_from "graph" (headrace init --layers-from graph) proposes layers from the '
           'import graph')
# With layers_from auto, the default since design A7 of 2026-11-13 (ruling A7.10b): the note, step and comment name
# both facts, no directory name the inference knows and the decline of the import graph inference
AUTO_NOTE = ("no layers were inferred: no directory carries a name the inference knows (such as views, services, "
             "repositories, or models), and the import graph gives no proposal (fewer than 20 source files), so the "
             "layer dependency check stays off until layers are written in the rules file; the layer syntax is in "
             "CONFIG.md, section 2 (Layers)")
AUTO_CLAUSE = ("no directory carries a name the inference knows, and the import graph gives no proposal: fewer than 20 "
               "source files")
AUTO_STEP = (f"  - no layers were inferred ({AUTO_CLAUSE}): write them by hand in .headrace/rules.yaml for the layer check "
             "to run, then run headrace rules check")
AUTO_COMMENT = (f"# No layers were inferred ({AUTO_CLAUSE}): the layer check stays off\n# until layers are written here by "
                "hand (CONFIG.md, section 2)\nlayers: []\n")
NO_LAYER_STEP = ("  - no layers were inferred: write them by hand in .headrace/rules.yaml for the layer check to run, "
                 "then run headrace rules check")
REVIEW_STEP = "  - review the layers in .headrace/rules.yaml, then run headrace rules check"
NO_LAYER_COMMENT = ("# No layers were inferred (no directory carries a name the inference knows): the layer check "
                    "stays off\n# until layers are written here by hand (CONFIG.md, section 2)\nlayers: []\n")
LAYERS_OFF_INFO = "info: the layer dependency check is off because no layers are configured"


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _flat(tmp_path) -> Path:
    return _write(tmp_path / "flat", {"pyproject.toml": "", "pkg/__init__.py": "", "pkg/core.py": "x = 1\n"})


def _layered(tmp_path) -> Path:
    return _write(tmp_path / "layered", {"pyproject.toml": "", "src/views/page.py": "x = 1\n",
                                         "src/services/job.py": "y = 2\n"})


@pytest.fixture(autouse=True)
def controlled_path(tmp_path_factory, monkeypatch):
    """Decision D14 of 2026-11-12: init's output does not depend on the host (no headrace-mcp reachable)"""
    from headrace import cli_init
    monkeypatch.setenv("PATH", str(tmp_path_factory.mktemp("controlled-path")))
    monkeypatch.setattr(cli_init, "_recorded_command", lambda name, windows: None)
    monkeypatch.setattr(cli_init, "_scripts_directory", lambda user: None)


def _run(argv, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = main()
    return code, capsys.readouterr().out


def test_generate_rules_notes_that_no_layer_was_inferred(tmp_path):
    rules = Headrace(str(_flat(tmp_path))).generate_rules()
    assert rules["layers"] == []
    assert rules["notes"] == [AUTO_NOTE]
    assert Headrace(str(_flat(tmp_path))).generate_rules(layers_from="names")["notes"] == [NO_LAYER_NOTE + POINTER]


def test_generate_rules_has_no_note_when_layers_were_inferred(tmp_path):
    rules = Headrace(str(_layered(tmp_path))).generate_rules()
    assert [layer["name"] for layer in rules["layers"]] == ["presentation", "services"]
    assert rules["notes"] == []


def test_the_mcp_tool_returns_the_notes(tmp_path):
    assert GenerateRulesTool().execute_tool(Headrace(str(_flat(tmp_path))), {})["notes"] == [AUTO_NOTE]
    assert GenerateRulesTool().execute_tool(Headrace(str(_layered(tmp_path))), {})["notes"] == []


def test_a_template_with_layers_needs_no_note(tmp_path):
    root = _write(tmp_path / "r", {"DESCRIPTION": "Package: p\nVersion: 0.1\n", "R/a.R": "f <- function() 1\n"})
    rules = Headrace(str(root)).generate_rules(template="r_package")
    assert rules["layers"] and rules["notes"] == []


def test_init_without_layers_says_so_in_its_steps_and_in_the_rules_file(tmp_path, monkeypatch, capsys):
    root = _flat(tmp_path)
    code, out = _run(["init", str(root)], monkeypatch, capsys)
    assert code == 0
    assert AUTO_STEP in out.splitlines() and REVIEW_STEP not in out.splitlines()
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert AUTO_COMMENT in text
    rules = yaml.safe_load(text)
    assert rules["layers"] == [] and "notes" not in rules


def test_init_with_layers_keeps_its_review_step_and_writes_no_notes(tmp_path, monkeypatch, capsys):
    root = _layered(tmp_path)
    code, out = _run(["init", str(root)], monkeypatch, capsys)
    assert code == 0
    assert REVIEW_STEP in out.splitlines() and NO_LAYER_STEP not in out.splitlines()
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "No layers were inferred" not in text and "notes" not in yaml.safe_load(text)


def test_rules_check_says_the_layer_check_is_off_without_layers(tmp_path, monkeypatch, capsys):
    root = _flat(tmp_path)
    _run(["init", str(root)], monkeypatch, capsys)
    code, out = _run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 0
    assert out.splitlines().count(LAYERS_OFF_INFO) == 1


def test_rules_check_with_layers_has_no_such_line(tmp_path, monkeypatch, capsys):
    root = _layered(tmp_path)
    _run(["init", str(root)], monkeypatch, capsys)
    code, out = _run(["rules", "check", str(root)], monkeypatch, capsys)
    assert code == 0 and LAYERS_OFF_INFO not in out
    # no rules file: the built-in default layers apply, so the check is on
    code, out = _run(["rules", "check", str(_write(tmp_path / "bare", {"pyproject.toml": "", "a.py": ""}))],
                     monkeypatch, capsys)
    assert LAYERS_OFF_INFO not in out


# ---------- Layer directories found but left out (rework RN1 of 2026-11-12) ----------

LEFT_OUT_NOTE = ("no layers were inferred: each layer directory found (api) was left out because it holds a "
                 "sub-project of another language or is one, so the layer dependency check stays off until layers are "
                 "written in the rules file; the layer syntax is in CONFIG.md, section 2 (Layers)")
LEFT_OUT_STEP = ("  - no layers were inferred (each layer directory found was left out: api): write them by hand in "
                 ".headrace/rules.yaml for the layer check to run, then run headrace rules check")
LEFT_OUT_COMMENT = ("# api left out because it holds go api/inv; add its python layer by hand\n"
                    "# No layers were inferred (each layer directory found was left out: api): the layer check stays "
                    "off\n# until layers are written here by hand (CONFIG.md, section 2)\nlayers: []\n")


def _left_out(tmp_path, name="left") -> Path:
    """A Python project whose one layer directory, api, holds a Go module beside its Python file (review round 1,
    lens 2, L2-1)"""
    files = {f"core/m{i}.py": f"def f{i}():\n    return 1\n" for i in range(1, 6)}
    files.update({"api/handlers.py": "def h():\n    return 1\n", "api/inv/go.mod": "module example.com/inv\n\ngo 1.21\n"})
    files.update({f"api/inv/f{i}.go": f"package inv\n\nfunc F{i}() {{}}\n" for i in range(1, 4)})
    return _write(tmp_path / name, files)


def _two_left_out(tmp_path) -> Path:
    root = _left_out(tmp_path, "two")
    return _write(root, {"web/page.py": "x = 1\n", "web/go.mod": "module example.com/web\n\ngo 1.21\n",
                         "web/main.go": "package main\n\nfunc main() {}\n"})


def test_generate_rules_names_the_layer_directories_left_out(tmp_path):
    rules = Headrace(str(_left_out(tmp_path))).generate_rules()
    assert rules["layers"] == []
    assert rules["notes"] == [LEFT_OUT_NOTE]


def test_the_mcp_tool_names_them_as_well(tmp_path):
    """the tool's answer quotes each directory, a name of the repository (design K12, line Q)"""
    assert GenerateRulesTool().execute_tool(Headrace(str(_left_out(tmp_path))), {})["notes"] == [
        LEFT_OUT_NOTE.replace("(api)", "('api')")]


def test_every_directory_left_out_is_named(tmp_path):
    rules = Headrace(str(_two_left_out(tmp_path))).generate_rules()
    assert rules["layers"] == []
    assert rules["notes"] == [LEFT_OUT_NOTE.replace("(api)", "(api, web)")]


def test_init_names_the_layer_directories_left_out(tmp_path, monkeypatch, capsys):
    root = _left_out(tmp_path)
    monkeypatch.chdir(root)
    code, out = _run(["init"], monkeypatch, capsys)
    assert code == 0
    assert LEFT_OUT_STEP in out.splitlines() and NO_LAYER_STEP not in out and REVIEW_STEP not in out
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "presentation: " + LEFT_OUT_COMMENT[2:] in text
    assert "no directory carries a name" not in text
    assert yaml.safe_load(text)["layers"] == []


def test_init_names_every_directory_left_out(tmp_path, monkeypatch, capsys):
    root = _two_left_out(tmp_path)
    monkeypatch.chdir(root)
    code, out = _run(["init"], monkeypatch, capsys)
    assert code == 0
    assert LEFT_OUT_STEP.replace(": api)", ": api, web)") in out.splitlines()
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert "# No layers were inferred (each layer directory found was left out: api, web): " in text
