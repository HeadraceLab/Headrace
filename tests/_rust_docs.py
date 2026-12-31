"""The shared header of the Rust docs guard, split out of tests/test_rust_docs.py: the documents it reads, the lint
names, the test names, the common names, the shell message, the skip sentence, and the helpers that hold no assert
(those that do stay in the test modules, so that pytest rewrites their asserts)."""
import re
from pathlib import Path

from headrace.checkers import naming
from headrace.checkers.coverage import TestCoverageChecker
from headrace.core import RUST_FILE_OUTSIDE_RUST_PROJECT

import _changelog


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
CONTRIBUTING = (ROOT / "docs" / "CONTRIBUTING.md").read_text(encoding="utf-8")

OUTSIDE_NOTE = RUST_FILE_OUTSIDE_RUST_PROJECT.format(language="<language>")
RUST_LINTS = (naming._RUST_FUNCTION_LINT, naming._RUST_CLASS_LINT, naming._RUST_CONSTANT_LINT)
# The test file names of a Rust source file, as the documents write them
RUST_TEST_NAMES = tuple(pattern.format(stem="<stem>") for pattern in TestCoverageChecker.LANGUAGE_TEST_PATTERNS["rust"])
# The common names of duplicate detection for Rust (design section 2.6, the duplicate work of the milestone), in the
# order the documents list them
RUST_COMMON_NAMES = ("`Error`, `Config`, `Builder`, `Options`, `Args`, `Cli`, `Result`, `new`, `default`, `main`, "
                     "`run`, and `build`")
SHELL_MESSAGE = "forbidden pattern 'Command with a shell': dangerous call"
UNREADABLE_NOTE = "function length for Rust (tree-sitter could not read N functions of this file)"


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and 0.1.2"""
    return _changelog.since("internal 0.1.1", kind)
