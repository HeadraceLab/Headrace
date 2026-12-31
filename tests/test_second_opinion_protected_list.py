"""enforcement_status's second_opinion.protected and the closing of safe_write are one reading of protect (the lead's
ruling L2 of round 6, class A: one fact, what protect closes, had two readers). For every form of protect, every path
the list covers is refused and every refused path is covered by the list; a protect of exclusions only lists what it
closes as the rule says it (every file, "**", but the exclusions), not as a list of files.

No provider runs here."""
import sys
from types import SimpleNamespace

import pytest

from headrace.checkers.path_globs import glob_match
from headrace.core_second_opinion_closed import closed_reason, protected_list

PY = sys.executable
PATHS = ["src/z.py", "tools/review.py", "tools/x/a.py", "tools/y.py", "lib/a.py", "notes.md", "tools/x/b/c.py"]


def _covered(listed, path):
    """Whether the list, read as it says (a directory with a trailing slash, globs, ! exclusions that reopen what a
    glob of protect closes, the floor's paths closed whatever an exclusion says), covers the path"""
    floor = [entry for entry in listed if not entry.startswith("!") and not set("*?[") & set(entry)]
    if any(path == entry or (entry.endswith("/") and path.startswith(entry)) for entry in floor):
        return True
    reopened = any(glob_match(entry[1:], path) for entry in listed if entry.startswith("!"))
    return not reopened and any(glob_match(entry, path) for entry in listed
                                if not entry.startswith("!") and set("*?[") & set(entry))


@pytest.mark.parametrize("protect, wrong", [
    (None, False), ([], False), (["tools/**"], False), (["!tools/x/**"], False), (["tools/**", "!tools/x/**"], False),
    (["src/*.py"], False), (["!tools/x/**", "!lib/**"], False), (["src/*.py", "!src/z.py"], False), ([5], True),
])
def test_the_list_covers_exactly_what_is_refused(tmp_path, protect, wrong):
    root = tmp_path / "p"
    for rel in PATHS:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("VALUE = 1\n", encoding="utf-8")
    settings = {"protect": protect} if protect is not None else {}
    if wrong:
        settings = {"protect": None, "protect_wrong": True}
    opinion = SimpleNamespace(command=[PY, "-I", "tools/review.py"], settings=settings)
    listed = protected_list(opinion, root)
    for path in PATHS:
        refused = closed_reason(opinion, root, path, path) is not None
        assert refused is _covered(listed, path), (protect, listed, path, refused)


def test_an_exclusions_only_protect_is_listed_as_the_rule():
    """the reviewer's run: protect ["!tools/x/**"] refused src/z.py, while protected listed tools/review.py alone"""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "tools").mkdir()
        (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
        opinion = SimpleNamespace(command=[PY, "-I", "tools/review.py"], settings={"protect": ["!tools/x/**"]})
        assert protected_list(opinion, root) == ["!tools/x/**", "**", "tools/review.py"]
