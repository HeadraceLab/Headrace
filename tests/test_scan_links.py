"""What the scan's readers take of its walk (headrace.scan_links, queue row AZ14-2): the links in the scope that the
designer's predicate counts (reading 8: a link is counted unless the scan enters its target), in the order of their
paths, the warnings of what the walk did not enter, each line naming five and counting the rest, the scope's test of
a directory (checkers.path_globs.directory_in_scope), and one MCP session in which every tool that names the links
and the unreadable directories says what the tree holds at the time of its answer (round 2, H1)."""
import json
import os
import sys
from types import SimpleNamespace

import pytest

from headrace.checkers.path_globs import directory_in_scope
from headrace.scan_links import scanned_links, unreadable_dirs_warning, walk_warnings
from headrace.source_links import LinkNotEntered, links_line, links_under


def _scanner(links, scope=None, unreadable=(), entered=("",)):
    from headrace.source_links import WalkedLinks
    walked = WalkedLinks()
    walked.found.extend(links)
    walked.entered.update(entered)
    return SimpleNamespace(walked_links=walked, scope=scope, unreadable_dirs=list(unreadable))


@pytest.mark.parametrize("scope,rel,inside", [
    (None, "lib/l", True), (["app/**"], "app/l", True), (["app/**"], "lib/l", False),
    (["app/**"], "app", True), (["**/*.py"], "lib/l", True), (["!lib/**"], "lib/l", False),
    (["!lib/**"], "app/l", True), (["src/*.py"], "src/gen", True), (["lib/in/**"], "lib", True),
])
def test_a_directory_is_in_the_scope_when_a_file_below_it_may_be(scope, rel, inside):
    assert directory_in_scope(scope, rel) is inside


def test_the_links_of_a_scanner_are_those_under_the_base_and_in_the_scope():
    links = [LinkNotEntered("app/l", "../x", "outside"), LinkNotEntered("lib/l", "../x", "outside")]
    assert scanned_links(_scanner(links, ["app/**"])) == links[:1]
    assert scanned_links(_scanner(links), "lib") == links[1:]


def test_the_warnings_name_the_unreadable_directories_then_the_links():
    links = [LinkNotEntered("src", "real", "inside", resolved="real")]
    assert walk_warnings(_scanner(links, unreadable=["locked"])) == [
        unreadable_dirs_warning(["locked"])[0], "the scan did not enter 1 directory symbolic link: src (leads to real)"]
    assert walk_warnings(_scanner([])) == []


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")
def test_the_empty_project_line_comes_right_after_the_warning(tmp_path):
    from headrace import Headrace
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (tmp_path / "real").mkdir()
    (root / "src").symlink_to("../real")
    warnings = Headrace(str(root)).project_map["warnings"]
    assert warnings == ["no python source files found under the project; the scan found no source files",
                        "the scan did not enter 1 directory symbolic link: src (leads outside the project: ../real)"]


def test_a_link_is_counted_unless_the_scan_enters_its_target():
    """The designer's reading 8, asked of the walk's own record of the directories it entered and of the scope"""
    inside = LinkNotEntered("src", "real", "inside", resolved="real")
    assert scanned_links(_scanner([inside], entered=("", "real"))) == []
    assert scanned_links(_scanner([inside], entered=("",))) == [inside]
    to_root = LinkNotEntered("self", ".", "inside", resolved="")
    assert scanned_links(_scanner([to_root])) == []
    scoped = LinkNotEntered("app/l", "../lib", "inside", resolved="lib")
    assert scanned_links(_scanner([scoped], ["app/**"], entered=("", "app", "lib"))) == [scoped]
    others = [LinkNotEntered("ext", "../x", "outside"), LinkNotEntered("gone", "nowhere", "nowhere", "ENOENT")]
    assert scanned_links(_scanner(others, entered=("", "ext", "gone"))) == others


def test_the_links_are_named_in_the_order_of_their_paths():
    """L1: one order in every output, the scan's warning too (the walk meets them in the file system's order)"""
    links = [LinkNotEntered("up", "..", "outside"), LinkNotEntered("b/l", "../x", "outside"),
             LinkNotEntered("a", "../x", "outside")]
    assert [link.path for link in scanned_links(_scanner(links))] == ["a", "b/l", "up"]
    assert walk_warnings(_scanner(links)) == [links_line(sorted(links))]
    assert walk_warnings(_scanner(links))[0].index("a (leads") < walk_warnings(_scanner(links))[0].index("up (leads")


def test_a_line_names_the_first_five_and_counts_the_rest():
    """L4: the links line is bounded as the unreadable directories' warning beside it is: five named, the count of
    all, then ", ..." (the JSON keeps every link)"""
    links = [LinkNotEntered(f"l{n}", "../x", "outside") for n in range(7)]
    named = ", ".join(f"l{n} (leads outside the project: ../x)" for n in range(5))
    assert links_line(links) == f"the scan did not enter 7 directory symbolic links: {named}, ..."
    assert links_line(links[:5]) == f"the scan did not enter 5 directory symbolic links: {named}"
    directories = [f"d{n}" for n in range(7)]
    assert unreadable_dirs_warning(directories) == [
        "7 directories cannot be read; the files in them were not scanned: d0, d1, d2, d3, d4, ..."]


def test_the_links_under_a_directory_are_not_those_of_a_sibling_that_extends_its_name():
    """L5 (the review's r3): app2/l lies beside app, not under it"""
    links = [LinkNotEntered("app/l", "../x", "outside"), LinkNotEntered("app2/l", "../x", "outside")]
    assert links_under(links, "app") == links[:1]
    assert links_under(links, "app/") == links[:1]


def _says(root, guard):
    """What each tool of one session says of the links and the unreadable directories: (check_project's links line
    and unreadable warning, then the same two of each tool that carries the scan's warnings)"""
    from conformance.entry_calls import _request
    from headrace.source_links import from_json

    def call(name, arguments):
        response = _request(root, "tools/call", {"name": name, "arguments": arguments}, guard)
        return json.loads(response["result"]["content"][0]["text"])

    check = call("check_project", {"path": ".", "detail": "full"})
    links = from_json(check.get("links_not_entered") or ())
    expected = unreadable_dirs_warning(check.get("unreadable_dirs") or []) + ([links_line(links)] if links else [])
    told = {}
    for name in ("scan_project", "analyze_architecture", "dependency_report"):
        warnings = call(name, {}).get("warnings") or []
        told[name] = [line for line in warnings if line.startswith("the scan did not enter") or "cannot be read" in line]
    return expected, told


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="symbolic links and a directory's mode (POSIX, not as root)")
def test_one_session_says_the_same_links_and_unreadable_directories_in_every_tool(tmp_path):
    """H1 of the review: in one server session, after a link is added or removed or a directory is made unreadable and
    readable again, each without a change of a source file, every tool that names such things says what check_project
    says (no tool answers from an older listing)"""
    from headrace import Headrace
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "lib").mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app" / "main.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (root / "lib" / "x.py").write_text("def g():\n    return 2\n", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    guard = Headrace(str(root))
    outside = "the scan did not enter 1 directory symbolic link: ext (leads outside the project: ../outside)"
    nowhere = ("the scan did not enter 1 symbolic link: gone (a symbolic link that leads nowhere (No such file or "
               "directory))")
    unreadable = unreadable_dirs_warning(["lib"])[0]
    steps = [
        ("first", lambda: None, []),
        ("a link added", lambda: os.symlink("../outside", root / "ext"), [outside]),
        ("the link removed", lambda: os.unlink(root / "ext"), []),
        ("a link that leads nowhere added", lambda: os.symlink("nowhere", root / "gone"), [nowhere]),
        ("the link removed again", lambda: os.unlink(root / "gone"), []),
        ("a directory made unreadable", lambda: os.chmod(root / "lib", 0), [unreadable]),
        ("the directory readable again", lambda: os.chmod(root / "lib", 0o755), []),
    ]
    try:
        for step, change, lines in steps:
            change()
            expected, told = _says(root, guard)
            assert expected == lines, step
            assert told == {name: lines for name in told}, step
    finally:
        os.chmod(root / "lib", 0o755)


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")
def test_the_api_names_the_links_of_the_listing_of_its_call(tmp_path):
    """Headrace.links_not_entered reads the scan results first, whose freshness check lists the tree: a link added after
    an earlier call is named by the next one (the review's H1 at the API)"""
    from headrace import Headrace
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app" / "main.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    guard = Headrace(str(root))
    assert guard.links_not_entered() == []
    os.symlink("../outside", root / "ext")
    assert [link.path for link in guard.links_not_entered()] == ["ext"]
    os.unlink(root / "ext")
    assert guard.links_not_entered() == []


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links (POSIX)")
def test_inside_a_scan_snapshot_the_links_are_those_of_the_snapshots_walk(tmp_path):
    """Within guard.scan_snapshot() Headrace.links_not_entered names the links of the walk the snapshot was taken by,
    without a walk of its own, even when the scanner lists the tree again inside the block (round 4, ruling 1: one
    walk per command; the links named are those of the listing the check used); outside the block a call lists again"""
    from headrace import Headrace
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "app" / "main.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "outside").mkdir()
    os.symlink("../outside", root / "ext")
    guard = Headrace(str(root))
    with guard.scan_snapshot():
        os.symlink("../outside", root / "later")
        guard._scanner._scanner.list_files()  # another listing inside the block
        assert [link.path for link in guard.links_not_entered()] == ["ext"]
    assert [link.path for link in guard.links_not_entered()] == ["ext", "later"]


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="a directory's mode (POSIX, not as root)")
def test_a_directory_without_sources_made_unreadable_is_said_by_every_tool_of_the_session(tmp_path):
    """H1's second half on its own (L-a of the second look): a directory that holds no source file becomes unreadable
    and readable again, so no source file is added, changed or removed; only the freshness check of what the walk did
    not enter can rebuild the scan's warnings"""
    from headrace import Headrace
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    (root / "notes").mkdir()
    (root / "pyproject.toml").write_text("[project]\nname = 'p'\n", encoding="utf-8")
    (root / "app" / "main.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    (root / "notes" / "readme.txt").write_text("text\n", encoding="utf-8")
    guard = Headrace(str(root))
    unreadable = unreadable_dirs_warning(["notes"])[0]
    try:
        for step, change, lines in (("first", lambda: None, []),
                                    ("made unreadable", lambda: os.chmod(root / "notes", 0), [unreadable]),
                                    ("readable again", lambda: os.chmod(root / "notes", 0o755), [])):
            change()
            expected, told = _says(root, guard)
            assert expected == lines, step
            assert told == {name: lines for name in told}, step
    finally:
        os.chmod(root / "notes", 0o755)
