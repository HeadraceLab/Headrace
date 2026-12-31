"""The notes of headrace init around the framework templates (design A10, ruling 13 and section 3b P3; decisions
"Batch 3, A10" point 7): init --template with a framework layout template prints per layer how many files of the
project it matches; plain init prints one note per framework it recognises by its markers and applies nothing.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

import pytest

from test_framework_templates import DJANGO_TREE, FASTAPI_TREE, LARAVEL_TREE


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


def _notes(lines, prefix="note: layer "):
    return [line for line in lines if line.startswith(prefix)]


# ---------- ruling 13: the per-layer notes of init --template ----------

def test_a_preset_names_the_files_each_layer_matches(tmp_path, monkeypatch, capsys):
    """One note per layer, in the template's order, counting each source file in the first layer that matches it
    (shop/tests/models.py counts for tests), "1 file" in the singular. Mutant: the count taken over every layer whose
    pattern matches (shop/tests/models.py counted for models too)"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, DJANGO_TREE), "--template", "django")
    assert _notes(lines) == [
        "note: layer 'tests' matches 6 files",
        "note: layer 'migrations' matches 2 files",
        "note: layer 'models' matches 3 files",
        "note: layer 'forms' matches 1 file",
        "note: layer 'serializers' matches 1 file",
        "note: layer 'views' matches 1 file",
        "note: layer 'admin' matches 1 file",
        "note: layer 'urls' matches 1 file",
    ]


def test_a_layer_without_files_says_so(tmp_path, monkeypatch, capsys):
    """A layer whose patterns match no source file: "matches no file of this project" (the missing-directory note
    cannot see ** patterns). Mutant: "matches 0 files" """
    files = {rel: text for rel, text in FASTAPI_TREE.items() if rel != "app/crud.py"}
    lines = _init(monkeypatch, capsys, _write(tmp_path, files), "--template", "fastapi")
    assert "note: layer 'crud' matches no file of this project and was left out" in _notes(lines)
    assert "note: layer 'api' matches 4 files" in _notes(lines)


def test_the_notes_follow_the_rules_line(tmp_path, monkeypatch, capsys):
    """The notes come right after the line that names the written rules file, before the next steps. Mutant: the
    notes printed after the next steps"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, LARAVEL_TREE), "--template", "laravel")
    first = lines.index("created .headrace/rules.yaml")
    # the note of the template's candidates comes first (stream init-candidates: a proposal's line right after the
    # rules line), then the seven layer notes
    notes = _notes(lines, "note: proposed ") + _notes(lines)
    assert lines[first + 1:first + 1 + len(notes)] == notes and len(notes) == 8
    assert lines.index("next steps:") > first + len(notes)


@pytest.mark.parametrize("template", ["strict", "r_standard"])
def test_other_templates_print_no_layer_note(tmp_path, monkeypatch, capsys, template):
    """The other templates keep their output: no per-layer note (the R structure templates print them since ruling T3
    of 2026-11-15, tests/test_structure_template_empty_layers.py). Mutant: the notes printed for every template"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {"R/a.R": "f <- function(x) x\n", "src/a.py": "A = 1\n"}),
                  "--template", template)
    assert _notes(lines) == []


def test_no_layer_note_when_the_rules_file_is_left_unchanged(tmp_path, monkeypatch, capsys):
    """An existing rules file left unchanged gets no note. Mutant: the notes printed whatever was written"""
    root = _write(tmp_path, {**DJANGO_TREE, ".headrace/rules.yaml": "layers: []\n"})
    lines = _init(monkeypatch, capsys, root, "--template", "django")
    assert ".headrace/rules.yaml exists, left unchanged (use --force to overwrite)" in lines
    assert _notes(lines) == []


# ---------- P3: the note of plain init ----------

FRAMEWORK_NOTE = "note: this looks like a {} project ({}); headrace init --template {} writes its layers"


def _framework_notes(lines):
    return _notes(lines, "note: this looks like")


def test_plain_init_recognises_django_and_applies_nothing(tmp_path, monkeypatch, capsys):
    """manage.py at the root: the note, and the rules file is the one init writes without the note (the inferred
    layers, the layout header). Mutant: the template applied when the marker is found"""
    root = _write(tmp_path / "a", DJANGO_TREE)
    lines = _init(monkeypatch, capsys, root)
    assert _framework_notes(lines) == [FRAMEWORK_NOTE.format("Django", "manage.py", "django")]
    other = _write(tmp_path / "b", {rel: text for rel, text in DJANGO_TREE.items() if rel != "manage.py"})
    other_lines = _init(monkeypatch, capsys, other)
    assert _framework_notes(other_lines) == []
    rules = (root / ".headrace/rules.yaml").read_text(encoding="utf-8")
    assert rules == (other / ".headrace/rules.yaml").read_text(encoding="utf-8")
    assert [line for line in lines if line not in _framework_notes(lines)] == [
        line.replace(str(other), str(root)) for line in other_lines]


def test_the_note_follows_the_rules_line(tmp_path, monkeypatch, capsys):
    """The note comes right after the line naming the written rules file. Mutant: the note printed last"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, DJANGO_TREE))
    assert lines[lines.index("created .headrace/rules.yaml") + 1] == FRAMEWORK_NOTE.format("Django", "manage.py",
                                                                                           "django")


def test_django_in_a_direct_subdirectory(tmp_path, monkeypatch, capsys):
    """manage.py one directory down (backend/manage.py) is a marker too, named by its path. Mutant: the root only"""
    files = {"backend/" + rel: text for rel, text in DJANGO_TREE.items()}
    lines = _init(monkeypatch, capsys, _write(tmp_path, files))
    assert _framework_notes(lines) == [FRAMEWORK_NOTE.format("Django", "backend/manage.py", "django")]


@pytest.mark.parametrize("rel, text, found", [
    ("pyproject.toml", "[project]\ndependencies = [\n    \"fastapi[standard]>=0.110\",\n]\n", True),
    ("backend/pyproject.toml", "[project]\ndependencies = ['FastAPI>=0.110']\n", True),
    ("pyproject.toml", "[tool.poetry.dependencies]\npython = '^3.12'\nfastapi = '^0.110'\n", True),
    ("requirements.txt", "uvicorn\nfastapi==0.110.0\n", True),
    ("requirements-dev.txt", "fastapi\n", True),
    ("pyproject.toml", "[project]\ndependencies = ['sentry-sdk[fastapi]>=2']\n\n[tool.fastapi]\napp = 'x'\n", False),
    ("requirements.txt", "fastapi-users==13\n# fastapi\n", False),
    ("a/b/pyproject.toml", "[project]\ndependencies = ['fastapi']\n", False),
])
def test_fastapi_is_recognised_by_its_requirement(tmp_path, monkeypatch, capsys, rel, text, found):
    """fastapi named as a requirement of a pyproject.toml or a requirements*.txt at the root or one directory down;
    an extra of another package, a package whose name starts with fastapi, a comment, a [tool.fastapi] table and a
    file two directories down are not markers. Mutant: any line that contains fastapi"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {rel: text, "app/main.py": "A = 1\n"}))
    expected = [FRAMEWORK_NOTE.format("FastAPI", f"fastapi in {rel}", "fastapi")] if found else []
    assert _framework_notes(lines) == expected


@pytest.mark.parametrize("files, found", [
    ({"artisan": "", "composer.json": json.dumps({"require": {"laravel/framework": "^12.0"}})}, True),
    ({"composer.json": json.dumps({"require": {"laravel/framework": "^12.0"}})}, False),
    ({"artisan": "", "composer.json": json.dumps({"require-dev": {"laravel/framework": "^12.0"}})}, False),
    ({"artisan": "", "composer.json": "{not json"}, False),
    ({"artisan": "", "composer.json": json.dumps(["laravel/framework"])}, False),
])
def test_laravel_is_recognised_by_artisan_and_composer(tmp_path, monkeypatch, capsys, files, found):
    """artisan and a composer.json whose require names laravel/framework, both at the root; a composer.json alone,
    one that names it only in require-dev, one that is no JSON object: no note. Mutant: composer.json alone"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {**files, "app/Models/User.php": "<?php\n"}))
    expected = [FRAMEWORK_NOTE.format("Laravel", "artisan and composer.json requiring laravel/framework",
                                      "laravel")] if found else []
    assert _framework_notes(lines) == expected


@pytest.mark.parametrize("dirs, found", [
    (["src/Domain", "src/Application"], True),
    (["src/Domain"], False),
    (["src/domain", "src/application"], False),
])
def test_clean_architecture_is_recognised_by_src_domain_and_application(tmp_path, monkeypatch, capsys, dirs, found):
    """The directories src/Domain and src/Application (case-sensitive, as the design names them). Mutant: src/Domain
    alone"""
    files = {f"{directory}/A.cs": "namespace A;\n" for directory in dirs}
    lines = _init(monkeypatch, capsys, _write(tmp_path, files))
    expected = [FRAMEWORK_NOTE.format("Clean Architecture", "src/Domain and src/Application",
                                      "clean_architecture")] if found else []
    assert _framework_notes(lines) == expected


def test_several_frameworks_give_one_note_each(tmp_path, monkeypatch, capsys):
    """A project with the markers of two frameworks: one note each, in the order of the templates. Mutant: only the
    first match noted"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {"manage.py": "", "requirements.txt": "fastapi\n",
                                                         "app/a.py": "A = 1\n"}))
    assert _framework_notes(lines) == [FRAMEWORK_NOTE.format("Django", "manage.py", "django"),
                                       FRAMEWORK_NOTE.format("FastAPI", "fastapi in requirements.txt", "fastapi")]


def test_no_framework_note_with_a_template_or_an_unchanged_file(tmp_path, monkeypatch, capsys):
    """init --template prints no framework note, nor does an init that leaves the rules file unchanged. Mutant: the
    note printed for init --template"""
    root = _write(tmp_path, DJANGO_TREE)
    assert _framework_notes(_init(monkeypatch, capsys, root, "--template", "strict")) == []
    assert _framework_notes(_init(monkeypatch, capsys, root)) == []


def test_a_symlinked_marker_is_not_followed(tmp_path, monkeypatch, capsys):
    """A manage.py or a directory one level down that is a symlink is not a marker (nothing outside the project is
    read). Mutant: symlinks followed"""
    outside = _write(tmp_path / "outside", {"manage.py": "", "pyproject.toml": "[project]\ndependencies=['fastapi']\n"})
    root = _write(tmp_path / "project", {"app/a.py": "A = 1\n"})
    try:
        (root / "manage.py").symlink_to(outside / "manage.py")
        (root / "linked").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks are not available")
    assert _framework_notes(_init(monkeypatch, capsys, root)) == []


def test_marker_names_are_case_sensitive(tmp_path, monkeypatch, capsys):
    """Manage.py and Artisan are no markers, on a case-insensitive file system too. Mutant: the name looked up by
    lstat alone"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, {"Manage.py": "", "app/a.py": "A = 1\n"}))
    assert _framework_notes(lines) == []


# ---------- the documents (decisions "Batch 3, A10" point 8) ----------

def _config_section():
    text = (Path(__file__).resolve().parents[1] / "CONFIG.md").read_text(encoding="utf-8")
    start = text.index("### Framework templates (`headrace init --template`)")
    return text[start:text.index("\n## 3. ", start)]


def test_config_quotes_the_notes_as_the_code_prints_them():
    """CONFIG.md section 2 quotes the three notes as the code formats them. Mutant: a word of a note changed in the
    code alone"""
    from headrace.cli_init_notes import FRAMEWORK_NOTE, LAYER_MATCHES_NO_FILE_NOTE, LAYER_MATCHES_NOTE
    section = _config_section()
    assert f"`{LAYER_MATCHES_NOTE.format(layer='models', files='12 files')}`" in section
    assert f"`{LAYER_MATCHES_NO_FILE_NOTE.format(layer='serializers')}`" in section
    assert f"`{FRAMEWORK_NOTE.format(framework='Django', marker='manage.py', template='django')}`" in section


def test_config_table_holds_every_layer_and_pattern_of_each_template():
    """Each row of the CONFIG.md table names its template's layers with their patterns, in order. Mutant: a pattern
    added to a template and not to the table"""
    from headrace.rule_templates_frameworks import FRAMEWORK_TEMPLATE_CONFIGS
    rows = {line.split("|")[1].strip().split(" ")[0].strip("`"): line for line in _config_section().splitlines()
            if line.startswith("| `")}
    for name, _, config in FRAMEWORK_TEMPLATE_CONFIGS:
        expected = ", ".join(f"`{layer['name']}` (" + ", ".join(f"`{p}`" for p in layer["pattern"]) + ")"
                             for layer in config["layers"])
        assert expected in rows[name], name


@pytest.mark.parametrize("template,files,missing_layer", [
    ("go_layout", {"go.mod": "module example.com/m\n", "cmd/app/main.go": "package main\n",
                   "internal/x/x.go": "package x\n"}, "pkg"),
    ("laravel", {rel: text for rel, text in LARAVEL_TREE.items() if not rel.startswith("app/Console/")}, "console"),
])
def test_the_per_layer_notes_replace_the_missing_directory_note(tmp_path, monkeypatch, capsys, template, files,
                                                                missing_layer):
    """T3-1 (the integrator of batch 3): when init --template prints the per-layer notes, the older missing-directory
    note is not printed beside them for the same layer. Mutant: the missing-directory note over the template's
    layers as before"""
    lines = _init(monkeypatch, capsys, _write(tmp_path, files), "--template", template)
    assert f"note: layer '{missing_layer}' matches no file of this project and was left out" in _notes(lines)
    assert not [line for line in lines if "names directories this project does not have" in line], lines
