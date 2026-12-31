"""The stream links-named (queue row AZ14-2, the designer's entry 2 B of 2026-12-04): a directory that is a symbolic
link is not entered by the scan, and the scan says so. The classifier, its words, the one source of the words of a
link that leads nowhere, and the guard that no other walk of the package classifies a link for a listing (the grid of
the entry points is tests/test_links_named_grid.py)."""
import ast
import json
import os
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / "real").mkdir(parents=True)
    (root / "real" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    return root


def test_the_classifier_tells_the_three_states_and_leaves_a_file_link_alone(tmp_path):
    from headrace.source_links import NOWHERE, INSIDE, OUTSIDE, link_not_entered
    root = _project(tmp_path)
    for name, target in (("src", "real"), ("ext", "../outside"), ("gone", "nowhere"), ("loop", "loop"),
                         ("f.py", "real/a.py")):
        os.symlink(target, root / name)
    found = {name: link_not_entered(os.fspath(root / name), name, root) for name in ("src", "ext", "gone", "loop",
                                                                                      "f.py", "real")}
    assert found["src"] == ("src", "real", INSIDE, "", "real")  # where it leads, every link resolved (reading 8)
    assert found["ext"] == ("ext", "../outside", OUTSIDE, "", "")
    assert found["gone"] == ("gone", "nowhere", NOWHERE, "No such file or directory", "")
    assert found["loop"] == ("loop", "loop", NOWHERE, "Too many levels of symbolic links", "")
    assert found["f.py"] is None and found["real"] is None  # a file link is read as a file; a directory is entered


def test_the_line_names_each_link_with_where_it_leads(tmp_path):
    from headrace.source_links import LinkNotEntered, links_line
    inside, outside = LinkNotEntered("src", "real", "inside"), LinkNotEntered("ext", "../x", "outside")
    gone = LinkNotEntered("gone", "nowhere", "nowhere", "No such file or directory")
    assert links_line([outside]) == "the scan did not enter 1 directory symbolic link: ext (leads outside the project: ../x)"
    assert links_line([inside, outside]) == ("the scan did not enter 2 directory symbolic links: src (leads to real), "
                                             "ext (leads outside the project: ../x)")
    assert links_line([inside, gone]) == ("the scan did not enter 2 symbolic links: src (leads to real), gone (a "
                                          "symbolic link that leads nowhere (No such file or directory))")
    assert links_line([]) == ""


def test_the_words_of_a_link_that_leads_nowhere_have_one_source(tmp_path):
    """Requirement 5: the state of reading 5 (cannot access path) and the named link are worded by one function"""
    from headrace.unsearchable import untold
    os.symlink("nowhere", tmp_path / "gone")
    from headrace.source_links import leads_nowhere
    assert untold(tmp_path / "gone", tmp_path) == f"gone is {leads_nowhere('No such file or directory')}"
    assert sorted(_wording("leads nowhere (")) == ["source_links.py"]


def _wording(words: str):
    """The modules whose strings (docstrings left out) hold words"""
    for path in sorted(PACKAGE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
                and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        if any(isinstance(node, ast.Constant) and isinstance(node.value, str) and words in node.value
               and id(node) not in docs for node in ast.walk(tree)):
            yield path.relative_to(PACKAGE).as_posix()


def test_the_empty_project_warning_gets_the_line_beside_it(tmp_path):
    from headrace import Headrace
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "a.py").write_text("x = 1\n", encoding="utf-8")
    os.symlink("../real", root / "src")
    warnings = Headrace(str(root)).project_map["warnings"]
    at = warnings.index("no python source files found under the project; the scan found no source files")
    assert warnings[at + 1] == ("the scan did not enter 1 directory symbolic link: src (leads outside the project: "
                                "../real)")


def test_the_guard_reads_the_links_under_a_path_and_in_the_scope(tmp_path):
    from headrace import Headrace
    root = _project(tmp_path)
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("scope:\n  - 'app/**'\n  - 'lib/in/**'\n", encoding="utf-8")
    for rel in ("app/l", "lib/out/l", "lib/in/l"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        os.symlink("../../../outside", root / rel)
    guard = Headrace(str(root))
    assert [link.path for link in guard.links_not_entered()] == ["app/l", "lib/in/l"]
    assert [link.path for link in guard.links_not_entered("lib")] == ["lib/in/l"]


# Every function of the package that walks directories (it decides whether to enter one: is_dir(follow_symlinks=False)
# or os.walk) and why it classifies no link for a listing; the scan's walk is the one that does (link_not_entered)
CLASSIFIES = "source_walk.walk_source_files"
WALKS = {
    "checkers/coverage._build_index": "finds the test files of the checked files; lists no file to check",
    "config_infer._layer_directories": "proposes layers to init; lists no file to check",
    "core_directory_listing._code_files_under": "the listing of check <dir>, report and check_project: their links "
                                                "come from the scan's walk through Headrace.links_not_entered",
    "derived._source_files": "lists Headrace's own source files for the token of the program; no file of a project",
    "detected_languages._walk": "counts the files per language for detection; lists no file to check",
    "detected_languages._marks": "looks for the build files of detection; lists no file to check",
    "detection._build_file_dir_below": "looks for a build file for detection; lists no file to check",
    "detection._source_file_within": "looks for one source file for detection; lists no file to check",
    "layer_subprojects._walk_down": "finds the sub-projects of other families; lists no file to check",
    "mcp_sections._has_directory": "asks whether a named directory is there; lists no file",
    "rule_templates_frameworks._top_directories": "names the top directories for a template; lists no file to check",
    "source_walk.holds_project_manifest": "looks for a manifest one level down; lists no file",
    CLASSIFIES: "the scan's walk: every link it does not enter goes through source_links.link_not_entered",
}


def test_a_link_that_gitignore_ignores_as_a_file_is_not_named(tmp_path):
    """A symbolic link is a file to .gitignore: `lnk` with `!lnk/` (a directory of that name is kept) still
    ignores a link named lnk, so the scan does not name it; a link .gitignore does not ignore is named beside it
    (the first look's mutant r6: the walk asked .gitignore only as for a directory)"""
    from headrace import Headrace
    root = _project(tmp_path)
    (root / ".gitignore").write_text("lnk\n!lnk/\n", encoding="utf-8")
    os.symlink("../outside", root / "lnk")
    os.symlink("../outside", root / "kept")
    assert [link.path for link in Headrace(str(root)).links_not_entered()] == ["kept"]


def _functions():
    for path in sorted(PACKAGE.rglob("*.py")):
        module = path.relative_to(PACKAGE).with_suffix("").as_posix()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                yield f"{module}.{node.name}", node


def _calls(node, attr: str, receiver=None) -> bool:
    return any(isinstance(call, ast.Call) and isinstance(call.func, (ast.Attribute, ast.Name))
               and getattr(call.func, "attr", getattr(call.func, "id", None)) == attr
               and (receiver is None or getattr(getattr(call.func, "value", None), "id", None) == receiver)
               for call in ast.walk(node))


def _walks(node) -> bool:
    entered = any(isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "is_dir"
                  and any(keyword.arg == "follow_symlinks" for keyword in call.keywords) for call in ast.walk(node))
    return entered or _calls(node, "walk", "os")


def test_every_walk_of_the_package_is_listed_with_its_reason():
    """A small guard, honest about its reach (L2 of the review): it sees a function that calls is_dir with the keyword
    follow_symlinks (a scandir walk that decides not to enter a link) or os.walk written as an attribute of os. It does
    NOT see a walk written another way: walk imported by name (from os import walk) or under an alias,
    Path.rglob, Path.glob, glob.glob or iglob, Path.iterdir, a hand-made os.scandir recursion that asks is_dir()
    without the keyword (which follows links) or skips is_symlink() silently. Such a walk is found by review, not here"""
    walks = sorted(name for name, node in _functions() if _walks(node))
    assert walks == sorted(WALKS), "a walk that is not listed, or a listed one that is gone: list it with its reason"


def test_only_the_scans_walk_classifies_a_link():
    """link_not_entered is called by record_links alone, and record_links by the scan's walk alone (through its step
    into a directory, source_walk._entered). It sees a call of these three names, bare or as an attribute; it does
    NOT see one under another name (imported with as) nor a second classifier written by hand (a LinkNotEntered built
    from os.readlink and os.path.isdir elsewhere): those are found by review"""
    callers = {word: sorted(name for name, node in _functions() if _calls(node, word))
               for word in ("link_not_entered", "record_links", "_entered")}
    assert callers == {"link_not_entered": ["source_walk.record_links"], "record_links": ["source_walk._entered"],
                       "_entered": [CLASSIFIES]}


def _linked_project(tmp_path: Path, name: str) -> Path:
    """A project with app/main.py and one directory link name leading outside it"""
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app" / "main.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    os.symlink("../outside", root / name)
    return root


def test_the_markdown_names_a_link_through_visible(tmp_path):
    """L5 (the review's r2): a control character in a link's name is shown, never written raw to a person"""
    from conformance.entry_calls import cli
    root = _linked_project(tmp_path, "e\x1b[31mred")
    code, out = cli(root, "check", "--format", "markdown", ".")
    assert "\x1b" not in out
    assert "the scan did not enter 1 directory symbolic link: e\\x1b[31mred (leads outside the project: ../outside)" \
        in out.splitlines()


def test_a_report_answer_holds_one_count_of_the_files_not_checked(tmp_path):
    """L5 (the review's r8): the report's JSON and its deprecated summary give the same files_not_checked"""
    from conformance.entry_calls import cli
    root = _linked_project(tmp_path, "ext")
    answer = json.loads(cli(root, "report", "--format", "json", ".")[1])
    assert answer["files_not_checked"] == {"total": 1, "by_kind": {"symlink": 1}}
    assert answer["summary"]["files_not_checked"] == answer["files_not_checked"]
