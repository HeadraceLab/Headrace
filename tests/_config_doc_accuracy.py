"""Helpers shared by tests/test_config_doc_accuracy.py and tests/test_config_doc_accuracy_behavior.py: the path of
CONFIG.md, its reader and writing the files of a project."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC = "CONFIG.md"


def _read(doc=DOC):
    return (ROOT / doc).read_text(encoding="utf-8")


def _project(root, files):
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root
