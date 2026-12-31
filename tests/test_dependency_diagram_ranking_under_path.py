"""With a directory path, the ranking of the directory diagram (RS9) and its count of what was left out consider
only the directories under the path (follow-up ruling S3): the directories of imported files outside the path no
longer push the part's own directories out, and they are not counted among those "a narrower path shows".

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
import re

import pytest

from headrace import Headrace
from headrace.tools.visualization_tools import DependencyVisualizationTool

# part/a, part/b, part/c hold 1, 2, 3 files; part/a/m0.py imports four files of ext/x and four of ext/y, which are
# larger than every directory of the part
FILES = {"pyproject.toml": "", "ext/__init__.py": "", "ext/x/__init__.py": "", "ext/y/__init__.py": ""}
for _name, _size in {"a": 1, "b": 2, "c": 3}.items():
    for _number in range(_size):
        FILES[f"part/{_name}/m{_number}.py"] = "x = 1\n"
FILES["part/a/m0.py"] = "".join(f"import ext.{d}.n{n}\n" for d in "xy" for n in range(4))
for _d in "xy":
    for _n in range(4):
        FILES[f"ext/{_d}/n{_n}.py"] = "x = 1\n"


def _labels(mermaid):
    return [label.rsplit(" (", 1)[0] for label in re.findall(r'\["([^"]*)"\]', mermaid)]


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


def test_the_directories_under_the_path_are_ranked(guard):
    """Before: ext/x and ext/y (4 files each) were drawn and the three directories of the part counted as left out.
    Mutant: the outside directories ranked with the part's own (the RS9 ranking of before)"""
    mermaid, granularity, depth, drawn, left_out = guard.dependency_diagram("t", "part", 2)
    assert (granularity, depth, drawn, left_out) == ("directory", 1, 14, 1)
    assert _labels(mermaid) == ["b/", "c/"]


def test_free_places_go_to_the_outside_directories_and_are_not_left_out(guard):
    """Every directory of the part fits: none is left out, the place left goes to the largest outside directory.
    Mutant: the outside directories counted as left out"""
    mermaid, granularity, depth, drawn, left_out = guard.dependency_diagram("t", "part", 4)
    assert (granularity, left_out) == ("directory", 0)
    assert _labels(mermaid) == ["/ext/x/", "a/", "b/", "c/"]


def test_the_note_counts_the_directories_under_the_path(guard):
    note = DependencyVisualizationTool().execute(guard, {"path": "part", "max_nodes": 2})["note"]
    assert "it shows the 2 directories with the most files and leaves out 1 more, which a narrower path shows" in note


def test_the_readme_says_so():
    """Mutant: GUIDE.md left as before"""
    from pathlib import Path
    readme = (Path(__file__).resolve().parent.parent / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert ("to the `max_nodes` directories that hold the most files, those under a directory `path` first (the `note` "
            "says how many of them were left out)") in readme
