"""K4, builder B: an exception at one of the product's own sites is the answer of that site, not the end of the run
(work order K4 of 2026-12-19, section 2, "Rows the rule cannot reach"; its test 10)."""
import json
import sys
import types
from unittest.mock import MagicMock

import pytest

from headrace import mcp_server


# -- C01-7: the server's one boundary of a tool call ----------------------------------------------------------------

def _raise(*_args, **_kwargs):
    raise OSError("/an/absolute/place cannot be read")


def _fake_session():
    return types.SimpleNamespace(guard_for_call=lambda: MagicMock(), roots=types.SimpleNamespace(closed=False),
                                 version=None)


@pytest.mark.parametrize("site", ["retried", "closed_here", "nested_call"])
def test_an_error_before_a_tool_runs_is_the_tools_iserror(site, monkeypatch, capsys, tmp_path):
    """C01-7: what `retried`, `closed_here` or `nested_call` raises is the tool's isError with tool_failure's sentence
    (never a JSON-RPC -32603 carrying the message verbatim), and the post-call sensing still runs"""
    guard = MagicMock()
    guard.project_path = str(tmp_path)
    if site == "retried":
        monkeypatch.setattr(mcp_server, "_session", _fake_session())
    monkeypatch.setattr(mcp_server, site, _raise)
    sensed = []
    monkeypatch.setattr(mcp_server, "_schedule_post_call_sensing", sensed.append)
    tool = MagicMock()
    tool.get_schema.return_value = {"inputSchema": {"type": "object"}}
    tool.execute.return_value = {"result": "ok"}
    request = {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "my_tool", "arguments": {}}}
    mcp_server.handle_request(request, guard, {"my_tool": tool})
    answer = json.loads(capsys.readouterr().out.strip())
    assert "error" not in answer, answer
    assert answer["result"]["isError"] is True
    assert json.loads(answer["result"]["content"][0]["text"]) == {"error": "OSError: /an/absolute/place cannot be read"}
    tool.execute.assert_not_called()
    assert len(sensed) == 1


# -- 12-14: EnforcementLayer.safe_write ------------------------------------------------------------------------------

@pytest.mark.parametrize("content", [b"x = 1\n", None, 7])
def test_safe_write_of_bytes_fails(content, tmp_path):
    """12-14: content that is not text is a failed write, as content that cannot be encoded is; nothing is written"""
    from headrace.enforcement import EnforcementLayer
    (tmp_path / "keep.py").write_text("old = 1\n", encoding="utf-8")
    for name in ("new.py", "keep.py"):
        answer = EnforcementLayer(str(tmp_path)).safe_write(name, content)
        assert answer["success"] is False and answer["action"] == "failed", answer
        assert answer["error"] == (f"write failed, original file unchanged: {name} "
                                   f"(content is not text but {type(content).__name__})")
    assert not (tmp_path / "new.py").exists()
    assert (tmp_path / "keep.py").read_text(encoding="utf-8") == "old = 1\n"


# -- C13-14: walk_source_files' contract -----------------------------------------------------------------------------

def test_passed_without_extensions_is_refused(tmp_path):
    """C13-14: `passed` is called for the files outside the extensions, so without extensions it has no meaning; it is
    refused at entry (an API contract), not by a TypeError at the first gitignored or irregular file"""
    from headrace.source_walk import walk_source_files
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(TypeError, match="^walk_source_files: passed is given only with extensions$"):
        walk_source_files(str(tmp_path), None, gitignore=None, passed=lambda rel, entry: None)
    assert walk_source_files(str(tmp_path), (".py",), gitignore=None, passed=lambda rel, entry: None) == ["a.py"]


# -- C11-6: the tree-sitter time limit and the timer ------------------------------------------------------------------

@pytest.mark.parametrize("raw", ["1e8", "99999999.5", "1e300"])
def test_a_tree_sitter_timeout_above_the_timer_is_the_default_with_its_warning(raw, monkeypatch):
    """C11-6: a time limit the worker's timer cannot be armed with (macOS refuses more than 100,000,000 seconds; the
    worker arms the limit plus its grace) is the default, with the variable's warning naming the largest value taken"""
    from headrace import ts_worker_io
    said = []
    monkeypatch.setattr(ts_worker_io, "write_log", lambda message, level="info": said.append((level, message)))
    monkeypatch.setattr(ts_worker_io, "_warned", set())
    monkeypatch.setenv("HEADRACE_TREE_SITTER_TIMEOUT", raw)
    assert ts_worker_io.timeout_seconds() == ts_worker_io.DEFAULT_TIMEOUT
    assert said == [("warning", "HEADRACE_TREE_SITTER_TIMEOUT should be a positive number of at most 99999999; "
                                f"using the default 2: '{raw}'")]


def test_the_largest_tree_sitter_timeout_arms_the_timer(monkeypatch):
    """C11-6: the largest value taken, with the grace the worker adds, is a value the timer takes"""
    from headrace import ts_worker_io
    monkeypatch.setenv("HEADRACE_TREE_SITTER_TIMEOUT", "99999999")
    assert ts_worker_io.timeout_seconds() == 99999999
    assert ts_worker_io.timeout_seconds() + ts_worker_io._SELF_EXIT_GRACE <= ts_worker_io.TIMER_LIMIT_SECONDS


# -- 14-15: the glob reading of the Rust ancestor rule ----------------------------------------------------------------

def _chain_of_glob_modules(length: int, leaf: str) -> dict:
    """The parent drift.rs takes its own Own beside a glob of other.rs, which starts a chain of `length` modules each
    globbing the next; the last holds `leaf` (U1b shape "declared-beside-a-glob" with the chain behind its glob)"""
    from _rust_ancestor_cases import COCHANGE, DRIFT, LIB
    from _rust_ancestor_shapes import CRATE
    files = {"Cargo.toml": CRATE, LIB: "pub mod drift;\n" + "".join(f"pub mod c{k};\n" for k in range(1, length + 1)),
             DRIFT: "mod cochange;\nmod other;\npub use cochange::*;\npub use other::*;\npub struct Own;\n",
             COCHANGE: "use super::Own;\npub fn finish() {}\n",
             "src/drift/other.rs": "pub use crate::c1::*;\npub struct Helper;\n"}
    files.update({f"src/c{k}.rs": f"pub use crate::c{k + 1}::*;\n" for k in range(1, length)})
    files[f"src/c{length}.rs"] = leaf
    return files


@pytest.mark.parametrize("leaf, cycles", [("pub struct Leaf;\n", []), ("pub struct Own;\n", "kept")])
def test_a_chain_of_2000_glob_modules_resolves(tmp_path, leaf, cycles):
    """14-15: the reading of what a glob may bring follows a chain of 2,000 globbed modules (about three frames a
    module when it recursed: past the recursion limit) to its end on both detection paths. A leaf that declares
    nothing of the parent's leaves the child's edge to its parent out; a leaf that declares the parent's Own keeps it"""
    import sys
    from _rust_ancestor_cases import COCHANGE, DRIFT
    from test_rust_ancestor_cycles import _both_paths, _guard
    assert 3 * 2000 > sys.getrecursionlimit()
    found = _both_paths(_guard(tmp_path, _chain_of_glob_modules(2000, leaf)))
    if cycles == "kept":
        assert found[0] and found[0] == found[1] and all({COCHANGE, DRIFT} <= set(cycle) for cycle in found[0])
    else:
        assert found == ([], [])


# -- 17-22: the nearest workspace and configuration of a directory ------------------------------------------------------

_DEEP = "/".join(["d"] * 2000)  # 2,000 directories: past the recursion limit at one frame a directory


def test_a_workspace_2000_directories_deep():
    """17-22: the workspace of an importer 2,000 directories below its root is found (one frame a directory when the
    walk up the parents recursed), and so is that of every directory on the way, read once"""
    import sys
    from headrace.js_workspaces import JsWorkspaceIndex
    assert 2000 > sys.getrecursionlimit()
    index = JsWorkspaceIndex({"roots": {"": {}}, "packages": {"pkgs/a": {"name": "a", "root": ""}}})
    assert index.package_of("a/b", _DEEP + "/x.ts") == ("pkgs/a", "b")
    assert index.workspace_of(_DEEP[:999]) == "" and index.workspace_of("elsewhere") == ""
    assert JsWorkspaceIndex({"roots": {"r": {}}}).workspace_of(_DEEP) is None


def test_the_nearest_configuration_2000_directories_up():
    """17-22: the alias configuration nearest to an importer 2,000 directories below it is found"""
    from headrace.js_aliases import JsAliasIndex
    index = JsAliasIndex({"configurations": {"": {"base_url": "src"}, _DEEP[:1999]: {"base_url": "lib"}}})
    assert index.steps("m/x", _DEEP + "/x.ts") == [("lib/m/x", "lib/m")]  # base_url is project-relative
    assert index.steps("m/x", "y/" * 2000 + "x.ts") == [("src/m/x", "src/m")]


# -- C06-17: the walk for the sub-projects of other families ------------------------------------------------------------

class _Entry:
    def __init__(self, parent, name, is_dir):
        self.name, self.path, self._dir = name, parent + "/" + name, is_dir

    def is_dir(self, follow_symlinks=True):
        return self._dir

    def is_file(self, follow_symlinks=True):
        return not self._dir

    def is_symlink(self):
        return False


class _Listing:
    """What os.scandir returns: an iterator of entries that is also a context manager"""
    def __init__(self, entries):
        self._entries = iter(entries)

    def __iter__(self):
        return self

    def __next__(self):
        return next(self._entries)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def close(self):
        pass


def test_subprojects_below_2000_levels(tmp_path, monkeypatch):
    """C06-17: a sub-project of another family 2,000 directories down is found. The tree is served by os.scandir as
    a listing of names (no path of 2,000 levels fits PATH_MAX on macOS); os.walk recursed once a level before
    Python 3.12, so the walk that finds the sub-projects keeps its own stack"""
    import os
    from headrace.layer_subprojects import other_family_subprojects
    top, depth, real = str(tmp_path), 2000, os.scandir

    def scandir(path="."):
        rel = os.fspath(path)[len(top):].strip("/")
        if not os.fspath(path).startswith(top) or (rel and set(rel.split("/")) - {"d", "sub"}):
            return real(path)
        level = len(rel.split("/")) if rel else 0
        if rel.endswith("sub"):
            return _Listing([_Entry(os.fspath(path), "go.mod", False)])
        return _Listing([_Entry(os.fspath(path), "d" if level < depth else "sub", True)])

    monkeypatch.setattr(os, "scandir", scandir)
    found = other_family_subprojects(top, "python", ["python", "go"], gitignore=None)
    assert found == [("go", "/".join(["d"] * depth) + "/sub")]


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links")
def test_the_walk_for_subprojects_does_not_enter_a_linked_directory(tmp_path):
    """C06-17: the walk keeps what os.walk did: a symbolic link to a directory is not entered"""
    import os
    from headrace.layer_subprojects import other_family_subprojects
    (tmp_path / "outside" / "sub").mkdir(parents=True)
    (tmp_path / "outside" / "sub" / "go.mod").write_text("module m\n", encoding="utf-8")
    (tmp_path / "p" / "inner").mkdir(parents=True)
    (tmp_path / "p" / "inner" / "go.mod").write_text("module n\n", encoding="utf-8")
    os.symlink(tmp_path / "outside", tmp_path / "p" / "linked", target_is_directory=True)
    assert other_family_subprojects(str(tmp_path / "p"), "python", ["python", "go"], gitignore=None) == [("go", "inner")]


# -- 12-8 (digits): a version number of the team rules ------------------------------------------------------------------

@pytest.mark.parametrize("version", ["1.0." + "9" * 5000, "1234567890.0.0"])
def test_a_version_of_5000_digits_is_not_of_the_form(tmp_path, version):
    """12-8: a version number holds at most nine digits a part (a bound int() takes on every interpreter); a
    team_rules.json whose current version has more is not of the form x.y.z, so update_rule answers False and writes
    nothing, where it raised ValueError out of int() (more than 4,300 digits) before"""
    from headrace.team import RULES_FILE, TeamCollaboration
    from headrace.team_records import VERSION_PATTERN
    assert TeamCollaboration(str(tmp_path)).create_rule("naming", "naming", {"style": "snake_case"}, author="a")
    path = tmp_path / RULES_FILE
    data = json.loads(path.read_text(encoding="utf-8"))
    data["naming"]["current_version"] = data["naming"]["versions"][0]["version"] = version
    path.write_text(json.dumps(data), encoding="utf-8")
    before = path.read_bytes()
    assert TeamCollaboration(str(tmp_path)).update_rule("naming", {"style": "camelCase"}, author="b") is False
    assert path.read_bytes() == before
    assert VERSION_PATTERN.match(version) is None and VERSION_PATTERN.match("123456789.0.123456789")
