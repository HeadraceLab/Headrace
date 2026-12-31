"""init --template with a framework layout template leaves out a layer that matches no file of the project: the rules
file does not hold it, no forbidden_dependencies entry names it, and the per-layer note says "matches no file of this
project and was left out", so the commands that follow do not warn about a pattern that matches nothing (follow-up
tail T5, review round 3 lens 3, L3-4). A template none of whose layers matches writes layers: [] with the notes; the
other templates (not of category framework) are unchanged."""
import sys
from pathlib import Path

import pytest
import yaml

from test_framework_templates import DJANGO_TREE, FASTAPI_TREE


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _init(monkeypatch, capsys, root: Path, *extra):
    from headrace import cli
    monkeypatch.setattr(sys, "argv", ["headrace", "init", "--no-enforcement", *extra, str(root)])
    assert cli.main() == 0
    return capsys.readouterr().out.splitlines()


def _rules(root: Path) -> dict:
    return yaml.safe_load((root / ".headrace" / "rules.yaml").read_text(encoding="utf-8"))


def test_a_layer_without_files_is_left_out(tmp_path, monkeypatch, capsys):
    files = {rel: text for rel, text in DJANGO_TREE.items() if rel not in ("blog/forms.py", "blog/serializers.py")}
    files["blog/views.py"] = "from blog.models import Post\n\n\ndef post_list():\n    return Post\n"
    root = _write(tmp_path, files)
    lines = _init(monkeypatch, capsys, root, "--template", "django")
    assert "note: layer 'forms' matches no file of this project and was left out" in lines
    assert "note: layer 'serializers' matches no file of this project and was left out" in lines
    assert "note: layer 'views' matches 1 file" in lines
    layers = _rules(root)["layers"]
    names = [layer["name"] for layer in layers]
    assert names == ["tests", "migrations", "models", "views", "admin", "urls"]
    for layer in layers:
        assert not {"forms", "serializers"} & set(layer.get("forbidden_dependencies") or []), layer
    assert next(layer for layer in layers if layer["name"] == "models")["forbidden_dependencies"] == [
        "views", "admin", "urls", "tests"]
    # The commands that follow do not warn about a pattern that matches nothing
    from headrace import cli
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "check", "."])
    cli.main()
    captured = capsys.readouterr()
    assert "matches none of the scanned files" not in captured.out + captured.err


def test_a_template_none_of_whose_layers_matches_writes_no_layers(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, {"pyproject.toml": "[project]\nname = 'demo'\n", "lib/util.py": "X = 1\n"})
    lines = _init(monkeypatch, capsys, root, "--template", "fastapi")
    for name in ("tests", "api", "crud", "models", "core"):
        assert f"note: layer '{name}' matches no file of this project and was left out" in lines, name
    assert _rules(root)["layers"] == []


def test_a_template_whose_layers_all_match_is_written_whole(tmp_path, monkeypatch, capsys):
    from headrace.rule_templates_frameworks import FRAMEWORK_TEMPLATE_CONFIGS
    root = _write(tmp_path, FASTAPI_TREE)
    lines = _init(monkeypatch, capsys, root, "--template", "fastapi")
    assert not [line for line in lines if "was left out" in line]
    config = next(config for name, _, config in FRAMEWORK_TEMPLATE_CONFIGS if name == "fastapi")
    assert [layer["name"] for layer in _rules(root)["layers"]] == [layer["name"] for layer in config["layers"]]


@pytest.mark.parametrize("template", ["strict", "python_standard"])
def test_the_other_templates_are_unchanged(tmp_path, monkeypatch, capsys, template):
    """The templates that write no layers of their own (the project's own standard template: another family's is
    refused here, the ruling Q35); the R structure templates leave out their empty layers since ruling T3 of
    2026-11-15 (tests/test_structure_template_empty_layers.py)"""
    root = _write(tmp_path, {"pyproject.toml": "[project]\nname = 'demo'\n", "lib/util.py": "X = 1\n"})
    lines = _init(monkeypatch, capsys, root, "--template", template)
    assert not [line for line in lines if "was left out" in line]


# ---------- The step and the comment when every layer of the template was left out (row F14, RT-3; ruling T1 of
# 2026-11-15) ----------

TEMPLATE_NO_LAYERS_STEP = ("  - none of the layers of the template fastapi matches a directory of this project: write "
                           "layers by hand in .headrace/rules.yaml for the layer check to run, then run headrace rules check")
TEMPLATE_NO_LAYERS_COMMENT = ("# None of the layers of the template fastapi matches a directory of this project: the "
                              "layer check stays off\n# until layers are written here by hand (CONFIG.md, section 2)\n"
                              "layers: []\n")


def test_the_step_names_the_template_none_of_whose_layers_matches(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, {"pyproject.toml": "[project]\nname = 'demo'\n", "lib/util.py": "X = 1\n"})
    lines = _init(monkeypatch, capsys, root, "--template", "fastapi")
    assert TEMPLATE_NO_LAYERS_STEP in lines
    assert not [line for line in lines if "no layers were inferred" in line]
    text = (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8")
    assert TEMPLATE_NO_LAYERS_COMMENT in text and "No layers were inferred" not in text


def test_a_run_without_a_template_keeps_its_step(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path, {"pyproject.toml": "[project]\nname = 'demo'\n", "lib/util.py": "X = 1\n"})
    lines = _init(monkeypatch, capsys, root, "--layers-from", "names")
    assert ("  - no layers were inferred: write them by hand in .headrace/rules.yaml for the layer check to run, then "
            "run headrace rules check") in lines
    assert not [line for line in lines if "of the template" in line]
