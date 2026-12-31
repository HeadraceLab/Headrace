"""Headrace.dependency_diagram normalizes its path argument and refuses a path outside the project and a max_nodes
below 1 with a clear error (the designer's round, rework RS5, review finding L3-5).

Each docstring names the mutant run against the implementation (killed, then restored byte for byte).
"""
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.utils import PathOutsideProject

FILES = {
    "pyproject.toml": "",
    "main.py": "import src.app.a\n",
    "src/app/a.py": "import src.app.b\nimport lib.c\n",
    "src/app/b.py": "x = 1\n",
    "lib/c.py": "y = 2\n",
}


@pytest.fixture
def guard(tmp_path):
    root = tmp_path / "proj"
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return Headrace(str(root))


@pytest.mark.parametrize("spelling", ["src/", "./src", "./src/", "src/app/..", Path("src")],
                         ids=["slash", "dot", "dot-slash", "dotdot", "pathlib"])
def test_every_spelling_of_a_path_gives_the_diagram_of_its_canonical_form(guard, spelling):
    """Before: an empty diagram ("src/", "./src") or a TypeError (a Path). Mutant: path passed on as given"""
    canonical = guard.dependency_diagram("t", "src")
    assert canonical[3] == 3
    assert guard.dependency_diagram("t", spelling) == canonical


def test_an_absolute_path_inside_the_project_is_read_as_its_relative_form(guard):
    absolute = Path(guard.project_path).resolve() / "src"
    assert guard.dependency_diagram("t", str(absolute)) == guard.dependency_diagram("t", "src")


@pytest.mark.parametrize("outside", ["/nonexistent", "../elsewhere", ""])
def test_a_path_outside_the_project_is_refused(guard, outside):
    """Before: an empty diagram. Mutant: the path check left out"""
    with pytest.raises(PathOutsideProject):
        guard.dependency_diagram("t", outside)


@pytest.mark.parametrize("max_nodes", [0, -5])
def test_a_max_nodes_below_one_is_refused(guard, max_nodes):
    """Before: the directory diagram at depth 1. Mutant: the check left out"""
    with pytest.raises(ValueError, match=f"max_nodes must be at least 1, got {max_nodes}"):
        guard.dependency_diagram("t", ".", max_nodes)


def test_the_root_and_the_default_stay_as_before(guard):
    assert guard.dependency_diagram("t", ".")[0] == guard.visualize("dependencies", "t")
    assert guard.dependency_diagram("t") == guard.dependency_diagram("t", ".", 150)


def test_docs_api_says_how_path_and_max_nodes_are_read():
    """Mutant: the docs/API.md row left as before"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("`path` is a path in the project (relative to the project root or absolute, a `str` or `os.PathLike`; "
            "`.` for the whole project; a path outside the project raises `PathOutsideProject`") in api
    assert "a `max_nodes` below 1 raises `ValueError`" in api


def test_docs_api_says_when_the_file_diagram_is_the_one_of_visualize():
    """Rework RS7 (L3-7): the sentence held only without path. Mutant: the sentence of before"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert "up to `max_nodes` files it is the diagram of `Headrace.visualize(\"dependencies\")`." not in api
    assert ("for the whole project (`path` `.`), up to `max_nodes` files it is the diagram of "
            "`Headrace.visualize(\"dependencies\")`; with another `path`, the file diagram holds the files under it and "
            "the files they import directly, with the imports of the files under it") in api


def test_the_file_diagram_with_path_holds_the_part_and_its_direct_imports(guard):
    """What the corrected sentence says: src/app/a.py imports src/app/b.py and lib/c.py; main.py is left out"""
    mermaid = guard.dependency_diagram("t", "src")[0]
    assert '"app/a.py"' in mermaid and '"/lib/c.py"' in mermaid and "main.py" not in mermaid
    assert mermaid != guard.visualize("dependencies", "t")


@pytest.mark.parametrize("missing, shown", [("nope", "nope"), ("./src/ap/", "src/ap"), ("src/app/c.py", "src/app/c.py")])
def test_a_path_that_does_not_exist_raises_the_text_of_the_tools(guard, missing, shown):
    """Rework RS11. Before: an empty diagram. Mutant: the existence check left out"""
    with pytest.raises(ValueError) as raised:
        guard.dependency_diagram("t", missing)
    assert str(raised.value) == f"path does not exist in the project: {shown}"
    assert not isinstance(raised.value, PathOutsideProject)


def test_docs_api_says_a_missing_path_raises():
    """Mutant: the docs/API.md row left as before"""
    api = (Path(__file__).resolve().parent.parent / "docs" / "API.md").read_text(encoding="utf-8")
    assert ("a path that does not exist in the project raises `ValueError` (`path does not exist in the project: "
            "<path>`)") in api
