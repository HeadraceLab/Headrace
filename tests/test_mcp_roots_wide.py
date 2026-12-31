"""Ruling R8-3 of the follow-up round (2026-11-13): a client root that is the root of the file system or the user's
home directory is not usable (rule 5's fallback), with a stderr line that names the root and says that HEADRACE_PROJECT
can name such a directory on purpose. These tests never scan such a directory: the home directory is a stub under
the test's temporary directory, and the guard builder refuses every directory but the test's own projects, so a
wrong choice shows as a recorded build, never as a walk."""
import os

import pytest

from _mcp_client import INITIALIZED, LIST_CHANGED, Client, call, close_all, initialize, roots_answer, tool_payload


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _project(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    return root


@pytest.fixture
def home(tmp_path, monkeypatch):
    stub = tmp_path / "home"
    stub.mkdir()
    monkeypatch.setenv("HOME", str(stub))
    monkeypatch.setenv("USERPROFILE", str(stub))
    assert os.path.expanduser("~") == str(stub)
    return stub


@pytest.fixture
def start(tmp_path, home, monkeypatch):
    root = _project(tmp_path / "start")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def builds(tmp_path, monkeypatch):
    """Every directory a guard is built for besides the start directory (built by the client's first guard); only the
    test's own projects are built"""
    from headrace import mcp_server
    built = []
    build = mcp_server._guard_at

    def guard_at(path):
        if os.path.realpath(path) != os.path.realpath(tmp_path / "start"):
            built.append(str(path))
        if not str(path).startswith(str(tmp_path)) or os.path.realpath(path) == os.path.realpath(tmp_path / "home"):
            raise RuntimeError("refused by the test: no scan of a wide directory")
        return build(path)

    monkeypatch.setattr(mcp_server, "_guard_at", guard_at)
    return built


@pytest.fixture
def logged(monkeypatch):
    from headrace import mcp_roots
    lines = []
    monkeypatch.setattr(mcp_roots, "write_log", lambda message, level="info": lines.append((level, message)))
    return lines


def _fs_root():
    return os.path.abspath(os.sep)


def _uri(path):
    return "file://" + ("" if str(path).startswith("/") else "/") + str(path).replace(os.sep, "/")


def _asked(client):
    client.send(initialize(), INITIALIZED)
    assert client.recv()["id"] == 1
    return client.recv()


def _bound_to(client, id_):
    client.send(call(id_, "enforcement_status"))
    return tool_payload(client.recv(timeout=10))["project_path"]


@pytest.mark.parametrize("which", ["file-system root", "home directory"])
def test_a_wide_root_is_not_used_and_no_scan_starts(start, home, builds, logged, which):
    wide = _fs_root() if which == "file-system root" else str(home)
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, uris=[{"uri": _uri(wide)}]))
    assert _bound_to(client, 2) == str(start)
    assert builds == []
    what = "the root of the file system" if which == "file-system root" else "the home directory"
    assert [message for level, message in logged if level == "warning"] == [
        f"the client's workspace roots are not used ({wide} is {what}; HEADRACE_PROJECT can name such a directory on "
        f"purpose); Headrace checks the directory the server was started in: {start}"]
    client.close()


def test_a_wide_root_beside_a_usable_one_is_skipped_with_a_line(start, home, tmp_path, builds, logged):
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, uris=[{"uri": _uri(home)}, {"uri": _uri(workspace)}]))
    assert _bound_to(client, 2) == str(workspace)
    assert builds == [str(workspace)]
    assert [message for level, message in logged if level == "warning"] == [
        f"a workspace root of the client is not used ({home} is the home directory; HEADRACE_PROJECT can name such "
        "a directory on purpose)"]
    client.close()


def test_a_wide_root_after_a_bound_one_keeps_the_binding(start, tmp_path, builds):
    workspace = _project(tmp_path / "workspace")
    client = Client()
    request = _asked(client)
    client.send(roots_answer(request, workspace))
    assert _bound_to(client, 2) == str(workspace)
    client.send(LIST_CHANGED)
    second = client.recv()
    client.send(roots_answer(second, uris=[{"uri": _uri(_fs_root())}]))
    assert _bound_to(client, 3) == str(workspace)
    assert builds == [str(workspace)]
    client.close()


def test_choose_root_skips_wide_roots(start, home, tmp_path):
    from headrace.mcp_roots import choose_root
    workspace = _project(tmp_path / "workspace")
    assert choose_root({"roots": [{"uri": _uri(_fs_root())}]}, str(start))[0] is None
    assert choose_root({"roots": [{"uri": _uri(home)}]}, str(start))[0] is None
    # A directory inside the home directory is usable
    assert choose_root({"roots": [{"uri": _uri(workspace)}]}, str(start)) == (str(workspace), None)
    assert choose_root({"roots": [{"uri": _uri(home)}, {"uri": _uri(workspace)}]}, str(start))[0] == str(workspace)


def test_a_wide_root_is_refused_before_anything_touches_it(start, home, monkeypatch):
    """The file-system root and the home directory, as the client names them, are refused on their text: no stat, no
    real-path lookup, no listing of either (the work area boundary of 2026-11-13)"""
    from headrace.mcp_roots import choose_root
    wide = {os.path.normcase(_fs_root()), os.path.normcase(str(home))}
    touched = []

    def guarded(original):
        def call(path, *args, **kwargs):
            if isinstance(path, (str, os.PathLike)) and os.path.normcase(os.path.normpath(os.fspath(path))) in wide:
                touched.append(os.fspath(path))
                raise AssertionError(f"touched {path}")
            return original(path, *args, **kwargs)
        return call

    for name in ("stat", "lstat", "listdir", "scandir"):
        monkeypatch.setattr(os, name, guarded(getattr(os, name)))
    for name in ("isdir", "realpath", "exists"):
        monkeypatch.setattr(os.path, name, guarded(getattr(os.path, name)))
    for uris in ([{"uri": _uri(_fs_root())}], [{"uri": _uri(home)}], [{"uri": "file://localhost/"}]):
        root, reason = choose_root({"roots": uris}, str(start))
        assert root is None and "HEADRACE_PROJECT can name such a directory on purpose" in reason
    assert touched == []
