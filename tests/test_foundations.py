"""Shared foundations of the second round of fixes: path normalization (including case-insensitive file systems), iterative cycle detection, JS/TS import extraction."""
import os
from pathlib import Path

import pytest

from headrace.graph_json import find_cycles
from headrace.scanner import extract_js_imports
from headrace.utils import PathOutsideProject, resolve_in_project, to_project_relpath


def _case_insensitive(path: Path) -> bool:
    probe = path / "CaseProbe"
    probe.mkdir()
    try:
        return (path / "caseprobe").exists()
    finally:
        probe.rmdir()


class TestProjectPaths:
    def test_relpath_is_posix(self, tmp_path):
        (tmp_path / "src" / "views").mkdir(parents=True)
        assert to_project_relpath(tmp_path, os.path.join("src", "views", "a.py")) == "src/views/a.py"
        assert to_project_relpath(tmp_path, str(tmp_path / "src" / "views" / "a.py")) == "src/views/a.py"
        assert to_project_relpath(tmp_path, "./src/../src/views/a.py") == "src/views/a.py"

    def test_relpath_rejects_outside(self, tmp_path):
        with pytest.raises(PathOutsideProject):
            to_project_relpath(tmp_path, "../x.py")

    def test_case_is_canonicalised_on_case_insensitive_fs(self, tmp_path):
        if not _case_insensitive(tmp_path):
            pytest.skip("the file system is case-sensitive; this scenario does not arise")
        (tmp_path / "src" / "views").mkdir(parents=True)
        (tmp_path / "src" / "views" / "page.py").write_text("x = 1\n", encoding="utf-8")
        assert to_project_relpath(tmp_path, "SRC/Views/page.py") == "src/views/page.py"
        assert to_project_relpath(tmp_path, "src/VIEWS/new_file.py") == "src/views/new_file.py"
        assert resolve_in_project(tmp_path, "Src/views/Page.PY") == (tmp_path / "src" / "views" / "page.py").resolve()

    def test_case_preserved_for_new_components(self, tmp_path):
        (tmp_path / "src").mkdir()
        assert to_project_relpath(tmp_path, "src/NewDir/NewFile.py") == "src/NewDir/NewFile.py"


class TestFindCycles:
    def test_two_node_cycle(self):
        assert find_cycles([("a", "b"), ("b", "a")]) == [["a", "b"]]

    def test_triangle_and_tail(self):
        cycles = find_cycles([("x", "a"), ("a", "b"), ("b", "c"), ("c", "a")])
        assert cycles == [["a", "b", "c"]]

    def test_separate_components_sorted(self):
        cycles = find_cycles([("q", "p"), ("p", "q"), ("b", "a"), ("a", "b")])
        assert cycles == [["a", "b"], ["p", "q"]]

    def test_self_loop(self):
        assert find_cycles([("a", "a"), ("a", "b")]) == [["a"]]

    def test_long_chain_has_no_recursion_limit(self):
        edges = [(f"n{i}", f"n{i + 1}") for i in range(20000)]
        assert find_cycles(edges) == []
        edges.append(("n20000", "n0"))
        cycles = find_cycles(edges)
        assert len(cycles) == 1 and len(cycles[0]) == 20001 and cycles[0][0] == "n0"

    def test_cycle_is_a_real_path(self):
        edges = [("a", "b"), ("b", "c"), ("c", "a"), ("b", "a"), ("c", "b")]
        (cycle,) = find_cycles(edges)
        pairs = list(zip(cycle, cycle[1:] + cycle[:1]))
        assert all(p in set(edges) for p in pairs)


JS = """// import fake from 'commented-out';
/* import alsoFake from "block-comment";
   require('nope') */
import Default, {
  a,
  b,
} from './multi';
import './side-effect';
import * as ns from "../ns";
export * from './reexport-all';
export { x as y } from './reexport-named';
const lazy = await import('./lazy');
const legacy = require("./legacy");
const s = "import notReal from 'in-string'";
const t = `require('in-template')`;
import type { T } from './types';
"""


def test_extract_js_imports():
    found = extract_js_imports(JS)
    modules = [m for m, _ in found]
    assert modules == ["./multi", "./side-effect", "../ns", "./reexport-all", "./reexport-named", "./lazy",
                       "./legacy", "./types"]
    lines = dict(found)
    assert lines["./multi"] == 4 and lines["./side-effect"] == 8 and lines["./legacy"] == 13


@pytest.mark.parametrize("name,skip", [
    ("src", False), ("tests", False), ("pkg_utils", False),
    (".git", True), (".venv", True), (".venv312", True), (".tox", True), (".nox", True), (".mypy_cache", True),
    (".headrace", True), ("node_modules", True), ("__pycache__", True), ("site-packages", True),
    ("dist", True), ("build", True), ("headrace.egg-info", True), ("venv", True), ("env", True),
])
def test_should_skip_dir_by_name(tmp_path, name, skip):
    from headrace.scanner import should_skip_dir
    (tmp_path / name).mkdir()
    assert should_skip_dir(str(tmp_path), name, gitignore=None) is skip


def test_should_skip_virtualenv_with_any_name(tmp_path):
    from headrace.scanner import should_skip_dir
    (tmp_path / "py312env").mkdir()
    (tmp_path / "py312env" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    assert should_skip_dir(str(tmp_path), "py312env", gitignore=None) is True
