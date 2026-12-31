"""Cache and watching with .gitignore (gitignore design, section 8; test 39 of section 11): an edit of a .gitignore
shows as deleted or added files on the next listing, the signature entries of the .gitignore files read join the
manifest signature without a second walk, an edit of a .gitignore alone rebuilds the results, a new process drops the
entries of files an edit now ignores, and the signature of one listing never mixes with another's."""
import os
from pathlib import Path

from headrace import Headrace, source_walk
from headrace.gitignore import GitignoreIndex
from headrace.scanning import ProjectScanning


def write_tree(root: Path, files: dict) -> Path:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return root


TREE = {"pyproject.toml": "", ".gitignore": "*.log\n", "src/a.py": "A = 1\n", "gen/b.py": "B = 1\n"}


def _paths(project_map):
    return sorted(f["path"] for f in project_map["files"])


def test_an_edit_shows_as_deleted_and_added_files(tmp_path):
    root = write_tree(tmp_path, TREE)
    scanning = ProjectScanning(root, gitignore=GitignoreIndex(root))
    assert _paths(scanning.project_map) == ["gen/b.py", "src/a.py"]
    (root / ".gitignore").write_text("*.log\ngen/\n", encoding="utf-8")
    assert scanning.has_changes()
    assert _paths(scanning.project_map) == ["src/a.py"]
    (root / ".gitignore").write_text("*.log\n", encoding="utf-8")
    assert _paths(scanning.project_map) == ["gen/b.py", "src/a.py"]


def test_the_signature_holds_the_gitignore_entries_without_a_second_walk(tmp_path, monkeypatch):
    root = write_tree(tmp_path, {**TREE, "src/.gitignore": "x.py\n"})
    scanning = ProjectScanning(root, gitignore=GitignoreIndex(root))
    scanning.project_map
    entries = [entry for entry in scanning._manifest_signature if str(entry[0]).endswith(".gitignore")]
    assert [entry[0] for entry in entries] == [".gitignore", "src/.gitignore"]
    assert entries[0][1] == len("*.log\n") and len(entries[0][2]) == 32
    calls = []
    real = source_walk.walk_source_files

    def counting(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr("headrace.scanner.walk_source_files", counting)
    scanning._read_manifest_signature(scanning._infos)
    assert calls == []


def test_an_edit_of_a_gitignore_alone_rebuilds_the_results(tmp_path):
    root = write_tree(tmp_path, TREE)
    scanning = ProjectScanning(root, gitignore=GitignoreIndex(root))
    first = scanning.project_map
    assert scanning.project_map is first
    # A pattern that matches no file: the file set is unchanged, the results are built again from the same entries
    (root / ".gitignore").write_text("*.log\n*.tmp\n", encoding="utf-8")
    second = scanning.project_map
    assert second is not first and _paths(second) == _paths(first)


def test_the_switch_off_leaves_the_signature_without_gitignore_entries(tmp_path):
    root = write_tree(tmp_path, TREE)
    scanning = ProjectScanning(root, gitignore=None)
    scanning.project_map
    assert not any(str(entry[0]).endswith(".gitignore") for entry in scanning._manifest_signature)


def test_a_new_process_drops_the_entries_an_edit_now_ignores(tmp_path):
    root = write_tree(tmp_path, TREE)
    assert _paths(Headrace(str(root)).project_map) == ["gen/b.py", "src/a.py"]
    (root / ".gitignore").write_text("gen/\n", encoding="utf-8")
    assert _paths(Headrace(str(root)).project_map) == ["src/a.py"]


def test_the_signature_of_one_listing_never_mixes_with_another(tmp_path):
    root = write_tree(tmp_path, {**TREE, "src/.gitignore": "x.py\n", "gen/.gitignore": "y.py\n"})
    index = GitignoreIndex(root)
    first = index.begin_listing()
    index.enter("", listing=first)
    second = index.begin_listing()
    index.enter("", listing=second)
    index.enter("gen", listing=second)
    index.enter("src", listing=first)
    assert [entry[0] for entry in index.signature(first)] == [".gitignore", "src/.gitignore"]
    assert [entry[0] for entry in index.signature(second)] == [".gitignore", "gen/.gitignore"]
    read_a, read_b = [], []
    source_walk.walk_source_files(root, gitignore=index, gitignore_files=read_a)
    source_walk.walk_source_files(root / "gen", gitignore=GitignoreIndex(root / "gen"), gitignore_files=read_b)
    assert [entry[0] for entry in read_a] == [".gitignore", "gen/.gitignore", "src/.gitignore"]
    assert [entry[0] for entry in read_b] == [".gitignore"]


def test_the_key_of_a_cached_entry_holds_nothing_of_gitignore():
    assert "gitignore" not in Path(os.path.dirname(source_walk.__file__), "scanning.py").read_text(
        encoding="utf-8").split("def _entry_key")[1].split("def _record(")[0]
