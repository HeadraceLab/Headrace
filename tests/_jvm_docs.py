"""The shared header of the Java and Kotlin docs guard, split out of tests/test_jvm_docs.py: the documents it reads,
the install sentences and the common names read from the code, and the helpers that hold no assert (those that do
stay in tests/test_jvm_docs.py, so that pytest rewrites their asserts)."""
import re
from pathlib import Path

from headrace import tree_sitter_parser
from headrace.core import JAVA_FUNCTION_LENGTH_SKIPS, KOTLIN_FUNCTION_LENGTH_SKIPS

import _changelog


ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CONFIG = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
TESTING = (ROOT / "docs" / "TESTING.md").read_text(encoding="utf-8")
MATRIX = (ROOT / "scripts" / "test-matrix.sh").read_text(encoding="utf-8")

JVM_LANGUAGE_NAMES = {"java": "Java", "kotlin": "Kotlin"}
ALL_PUBLIC = "Python, JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, C++, R"
# The install sentences of the Java and Kotlin function length checks (written out in core.py, as the Go sentences are)
JAVA_INSTALL_NOTE = JAVA_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED]
KOTLIN_INSTALL_NOTE = KOTLIN_FUNCTION_LENGTH_SKIPS[tree_sitter_parser.NOT_INSTALLED]
# The common type names of the jvm family under duplication.skip_common_names, in the order the documents list them
# (test_the_listed_common_names_are_the_checker_s holds them to DuplicationChecker.JVM_COMMON_TYPE_NAMES)
JVM_COMMON_NAMES = ("`Main`, `Application`, `App`, `Config`, `Constants`, `Utils`, `Util`, `Helper`, `Helpers`, "
                    "`Module`, `Factory`, `Builder`, `Result`, `Request`, `Response`, `Model`, `Dto`, `Entity`, and "
                    "`Package`")


def _section(text, heading):
    start = text.index(heading)
    level = len(heading) - len(heading.lstrip("#"))
    following = re.search(r"^#{1,%d} " % level, text[start + len(heading):], re.M)
    return text[start:start + len(heading) + (following.start() if following else len(text))]


def _cells(row):
    return [cell.strip() for cell in row.strip().strip("|").split("|")]


def _mark(root: Path, marker: str) -> Path:
    path = root / marker
    if "." in Path(marker).name:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n", encoding="utf-8")
    else:
        path.mkdir(parents=True)
    return root


def _unreleased(kind):
    """The entries of that kind in every section above 0.1.1: [Unreleased] and the version not yet released"""
    return _changelog.since("internal 0.1.1", kind)
