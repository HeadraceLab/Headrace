"""The documents of the repository, as the guards of the documents read them (test support): every Markdown file at
the root and under docs/, by a glob, so a document added there reaches every guard (tests/test_doc_guards_reach.py)"""
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[1]


def documents(root: Optional[Path] = None) -> List[str]:
    """The paths, relative to root (the repository by default) and written with /, of the Markdown files at root and
    under root/docs/, the root's first, each in name order"""
    root = ROOT if root is None else root
    return sorted(path.name for path in root.glob("*.md")) + sorted(f"docs/{path.name}"
                                                                      for path in (root / "docs").glob("*.md"))
