"""The files that match no layer, by count and name (end-to-end campaign 1, P-014): in directory mode the summary
gives one note with their count and the first names instead of "the file matches no layer", while each file's own
note stays; and the dependency diagrams name their group "no layer" instead of "unknown". Nothing else of the output
changes.

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import json
import sys
from pathlib import Path

from headrace import Headrace, cli

import _changelog

FILE_NOTE = "layer dependencies (the file matches no layer)"
FIXTURE_A = {
    "pyproject.toml": "[project]\nname = 'shop'\n",
    "src/shop/__init__.py": "",
    "src/shop/views/catalog_view.py": "def show():\n    return 1\n",
    "src/shop/services/catalog_service.py": "def items():\n    return []\n",
    "tests/test_catalog_service.py": "def test_items():\n    assert True\n",
    "tests/test_catalog_view.py": "def test_show():\n    assert True\n",
    "tests/test_item_repository.py": "def test_fetch():\n    assert True\n",
    ".headrace/rules.yaml": ("layers:\n  - name: presentation\n    pattern: 'src/shop/views/**'\n"
                           "  - name: services\n    pattern: 'src/shop/services/**'\ntest_presence:\n  enabled: false\n"),
}
NOTE = ("layer dependencies: 4 files match no layer (src/shop/__init__.py, tests/test_catalog_service.py, "
        "tests/test_catalog_view.py, ...)")


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _run(monkeypatch, capsys, root: Path, *argv):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def test_the_directory_note_gives_the_count_and_the_first_names(tmp_path, monkeypatch, capsys):
    """check . names four files by count and the first three by path. Mutant: the per-file note kept in the
    directory's notes"""
    _, out = _run(monkeypatch, capsys, _write(tmp_path, FIXTURE_A), "check", ".")
    assert f"Skipped: {NOTE}" in out.splitlines()
    assert FILE_NOTE not in out


def test_the_json_output_keeps_each_files_note(tmp_path, monkeypatch, capsys):
    """The directory's skipped_checks hold the counted note, each file's skipped_checks its own note. Mutant: each
    file's own note reworded"""
    _, out = _run(monkeypatch, capsys, _write(tmp_path, FIXTURE_A), "check", ".", "--format", "json")
    data = json.loads(out)
    assert NOTE in data["skipped_checks"] and FILE_NOTE not in data["skipped_checks"]
    per_file = {entry["file"]: entry["skipped_checks"] for entry in data["files"]}
    assert FILE_NOTE in per_file["src/shop/__init__.py"] and FILE_NOTE not in per_file["src/shop/views/catalog_view.py"]


def test_one_and_three_files_are_named_in_full(tmp_path, monkeypatch, capsys):
    """One file: "1 file matches no layer (src/a.py)"; up to three files are all named, without "...". Mutant: the
    names cut after two"""
    root = _write(tmp_path / "one", {"pyproject.toml": "", "src/a.py": "A = 1\n", "src/views/v.py": "V = 1\n",
                                     ".headrace/rules.yaml": "layers:\n  - name: ui\n    pattern: 'src/views/**'\n"})
    _, out = _run(monkeypatch, capsys, root, "check", ".")
    assert "Skipped: layer dependencies: 1 file matches no layer (src/a.py)" in out.splitlines()
    files = {**FIXTURE_A}
    del files["tests/test_item_repository.py"]
    _, out = _run(monkeypatch, capsys, _write(tmp_path / "three", files), "check", ".")
    assert ("Skipped: layer dependencies: 3 files match no layer (src/shop/__init__.py, tests/test_catalog_service.py, "
            "tests/test_catalog_view.py)") in out.splitlines()


def test_the_single_file_check_keeps_its_note(tmp_path, monkeypatch, capsys):
    """check of one file is unchanged. Mutant: the counted note given for a single file"""
    _, out = _run(monkeypatch, capsys, _write(tmp_path, FIXTURE_A), "check", "src/shop/__init__.py")
    assert f"Skipped: {FILE_NOTE}" in out.splitlines()


def test_the_diagram_names_the_group_no_layer(tmp_path):
    """The dependency diagram draws the files of no layer in a group named "no layer" (a Mermaid id with the label),
    and the layers' own groups as before. Mutant: the group named unknown"""
    guard = Headrace(str(_write(tmp_path, FIXTURE_A)))
    diagram = guard.visualize_dependencies()
    assert 'subgraph no_layer_' in diagram and '["no layer"]' in diagram
    assert "subgraph unknown" not in diagram
    assert "    subgraph presentation\n" in diagram and "    subgraph services\n" in diagram


def test_the_documents_quote_the_texts():
    """CONFIG.md section 2 and the CHANGELOG quote the note and the group as the code writes them. Mutant: the note's
    wording changed in the code alone"""
    from headrace.core_directory_summary import no_layer_note
    root = Path(__file__).resolve().parents[1]
    config = (root / "CONFIG.md").read_text(encoding="utf-8")
    assert no_layer_note(["src/shop/__init__.py", "tests/test_catalog_service.py", "tests/test_catalog_view.py",
                          "tests/test_item_repository.py"]) == NOTE
    assert f"In the directory mode of `check`, the summary gives these files in one note, with their count and the " \
           f"first names, `{NOTE}`, and the dependency diagrams draw them in a group named `no layer`." in config
    unreleased = _changelog.since("internal 0.1.1")
    assert "- The files that match no layer: the directory mode of `check` names them in one note" in unreleased
