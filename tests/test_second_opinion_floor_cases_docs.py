"""The floor's cases, one table held to the program and to both documents (class I, the short look at 4c571776: the
third case, a path whose kind cannot be told, was said in the CHANGELOG only). Each row is a shape of what the
command's argument list names, what enforcement_status's `protected` lists for it (run through the program), and the
words that state the case in CONFIG.md (the sentence of what the floor closes) and in docs/API.md (the `protected`
field). A new case is a new row: the program, CONFIG.md and API.md then say it together, or this test fails.
No provider runs here."""
import os
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from headrace.core_second_opinion_closed import protected_list

REPO = Path(__file__).resolve().parent.parent
POSIX_MODES = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes: a file or directory locked by its mode")
PY = sys.executable

# shape -> (the element the command names, what `protected` lists, CONFIG.md's words, docs/API.md's words)
CASES = {
    "file": ("tools/review.py", ["tools/review.py"], "a file itself", "project-relative, links resolved"),
    "directory": ("tools", ["tools/"], "a directory with everything below it",
                  "a directory with a trailing `/`, closed with everything below it"),
    "not yet there": ("new.py", [], "a name not yet there with everything that would be below it",
                      "a name not yet there without a separator is closed and not listed"),
    "cannot be told": ("locked/sub/run.py", ["locked/sub/run.py/"],
                       "A path under a directory that cannot be searched is closed as a directory with everything "
                       "below it",
                       "a path under a directory that cannot be searched is listed as written, as a directory with a "
                       "trailing `/`"),
}


def _paragraph(path: Path, start: str) -> str:
    text = path.read_text(encoding="utf-8")
    found = sorted({block for block in text.split("\n\n") + text.split("\n") if block.lstrip().startswith(start)})
    found = [block for block in found if block.count("\n") == min(item.count("\n") for item in found)]
    assert len(found) == 1, (path, start, len(found))
    return " ".join(found[0].split())


@pytest.mark.parametrize("shape", [pytest.param(shape, marks=POSIX_MODES) if shape == "cannot be told" else shape
                                   for shape in CASES])
def test_the_program_lists_each_case_as_the_table_says(tmp_path, shape):
    element, listed, _, _ = CASES[shape]
    root = tmp_path / "p"
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "locked" / "sub").mkdir(parents=True)
    (root / "locked" / "sub" / "run.py").write_text("VALUE = 1\n", encoding="utf-8")
    opinion = SimpleNamespace(command=[PY, "-I", element], settings={})
    if shape == "cannot be told":
        (root / "locked").chmod(0)
    try:
        if shape == "cannot be told" and os.access(root / "locked", os.R_OK):
            pytest.skip("a root user searches every directory")
        assert protected_list(opinion, root) == listed
    finally:
        (root / "locked").chmod(stat.S_IRWXU)


@pytest.mark.parametrize("shape", list(CASES))
def test_both_documents_state_each_case(shape):
    _, _, config_words, api_words = CASES[shape]
    config = _paragraph(REPO / "CONFIG.md", "`safe_write` never writes what the second opinion closes")
    api = _paragraph(REPO / "docs" / "API.md", "- `enforcement_status` carries `second_opinion`")
    assert config_words in config, (shape, config_words)
    assert api_words in api, (shape, api_words)
