"""The corners of the JS/TS workspace rule that the independent review of 2026-11-25 found, as the lead ruled them
(review-jsws.md, F1 to F10): a manifest that is no regular file is skipped with a warning and never blocks (F2); a
declared entry of the package directory itself is read as a relative import of it, its index (F1); an empty list
of packages declares no workspace (F4); an array in exports gives its first entry that yields a target (F5); a bare
name of a Node built-in module is never a workspace import (F6); a declared entry that is a declaration file is
never taken (F8); a glob with [...] or {...} is reported once as one Headrace does not read, and names nothing (F10).
"""
import json
import logging
import os
import threading

import pytest

from headrace import Headrace
from headrace.js_workspaces import NODE_BUILTIN_MODULES, JsWorkspaceIndex, _exports, js_workspace_model

from _timing import fastest
from _js_workspace_projects import write_files

NOT_USED = "its workspace packages are not used to resolve JS/TS imports"


def _index(packages):
    return JsWorkspaceIndex({"roots": {"": {"manifest": "package.json", "globs": ["packages/*"]}},
                             "packages": {directory: dict({"root": "", "entries": [], "exports": {}}, **record)
                                          for directory, record in packages.items()}})


# ---------- F2: a manifest that is no regular file ----------

def _within(seconds, work, fifo):
    """work() in a thread, timed by the shared helper; a call still blocked after seconds is released by opening
    the pipe's other end (so the test never hangs) and fails the test"""
    found = {}
    thread = threading.Thread(target=lambda: found.update(seconds=fastest(work, runs=1)), daemon=True)
    thread.start()
    thread.join(seconds)
    if thread.is_alive():
        os.close(os.open(fifo, os.O_WRONLY | os.O_NONBLOCK))
        thread.join(seconds)
        pytest.fail("reading a named pipe blocked")
    return found["seconds"]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
@pytest.mark.parametrize("name", ["package.json", "pnpm-workspace.yaml", "lerna.json"])
def test_a_manifest_that_is_a_named_pipe_is_skipped_with_a_warning_and_never_blocks(tmp_path, caplog, name):
    root = write_files(tmp_path, {"package.json": {"name": "x"}, "src/a.js": "export const a = 1;\n"})
    fifo = root / "src" / name
    os.mkfifo(fifo)
    with caplog.at_level(logging.WARNING, logger="headrace"):
        seconds = _within(30, lambda: js_workspace_model(root, ["src/a.js"]), fifo)
    assert seconds < 10
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == [
        f"cannot read src/{name}: not a regular file; {NOT_USED}"]
    if name == "package.json":
        assert _within(30, lambda: Headrace(str(root)).check_file("src/a.js"), fifo) < 30


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_named_pipe_is_looked_at_before_it_is_opened(tmp_path, monkeypatch):
    """Look before opening: the pipe is never opened (the one reader of repository files looks first)"""
    from headrace import repository_files
    opened = []
    real_open = os.open
    monkeypatch.setattr(repository_files.os, "open", lambda path, *a, **k: opened.append(str(path)) or real_open(path, *a, **k))
    root = write_files(tmp_path, {"src/a.js": ""})
    os.mkfifo(root / "src" / "package.json")
    js_workspace_model(root, ["src/a.js"])
    assert not [path for path in opened if path.endswith("package.json") and "src" in path]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no named pipes on this system")
def test_a_pipe_that_appears_after_the_look_is_still_never_read_blocking(tmp_path, caplog, monkeypatch):
    """The open is non-blocking and refuses what is no regular file, so a pipe that replaces a regular file between
    the look and the open does not block either (the look is made to see a regular file)"""
    from headrace import repository_files
    regular = os.stat(write_files(tmp_path / "x", {"f": ""}) / "f")
    root = write_files(tmp_path / "p", {"src/a.js": ""})
    fifo = root / "src" / "package.json"
    os.mkfifo(fifo)
    real_stat = os.stat
    monkeypatch.setattr(repository_files.os, "stat",
                        lambda path, *a, **k: regular if str(path) == str(fifo) else real_stat(path, *a, **k))
    with caplog.at_level(logging.WARNING, logger="headrace"):
        assert _within(30, lambda: js_workspace_model(root, ["src/a.js"]), fifo) < 10
    assert f"cannot read src/package.json: not a regular file; {NOT_USED}" in [r.getMessage() for r in caplog.records]


# ---------- F1, F8: the declared entry ----------

@pytest.mark.parametrize("entry", [".", "./", "./."])
def test_a_declared_entry_of_the_package_directory_is_its_index(entry):
    """The base of the directory itself ends with / and is read as a relative import of it: the index only"""
    index = _index({"packages/ui": {"name": "ui", "entries": [entry]}})
    assert index.bases("ui", "apps/a.ts") == ["packages/ui/", "packages/ui/src/index", "packages/ui/index"]


def test_a_declared_directory_with_a_slash_is_read_as_its_index():
    index = _index({"packages/ui": {"name": "ui", "entries": ["./lib/"], "exports": {"./x": ["./x/"]}}})
    assert index.bases("ui", "apps/a.ts") == ["packages/ui/lib/", "packages/ui/src/index", "packages/ui/index"]
    assert index.bases("ui/x", "apps/a.ts") == ["packages/ui/x/", "packages/ui/x", "packages/ui/src/x"]


def test_a_declared_entry_that_is_a_declaration_file_is_never_taken(tmp_path):
    model = js_workspace_model(write_files(tmp_path, {
        "package.json": {"workspaces": ["packages/*"]},
        "packages/a/package.json": {"name": "a", "main": "index.d.ts", "module": "esm/a.d.mts"},
        "packages/b/package.json": {"name": "b", "main": "lib/b.d.cts", "module": "esm/b.js"},
        "packages/a/src/index.ts": "", "packages/b/esm/b.js": ""}), ["packages/a/src/index.ts", "packages/b/esm/b.js"])
    assert model["packages"]["packages/a"]["entries"] == []
    assert model["packages"]["packages/b"]["entries"] == ["esm/b.js"]


# ---------- F4: an empty list of packages ----------

@pytest.mark.parametrize("declaring", [
    {"package.json": {"workspaces": []}}, {"package.json": {"workspaces": {"packages": []}}},
    {"package.json": {"name": "r"}, "pnpm-workspace.yaml": "packages: []\n"},
    {"package.json": {"name": "r"}, "lerna.json": {"packages": []}}])
def test_an_empty_list_of_packages_declares_no_workspace(tmp_path, declaring):
    root = write_files(tmp_path, dict(declaring, **{"packages/a/package.json": {"name": "a"},
                                                   "packages/a/index.js": "export {};\n", "b.js": "export {};\n"}))
    assert js_workspace_model(root, ["packages/a/index.js", "b.js"]) == {"roots": {}, "packages": {}}
    scan = Headrace(str(root)).scan_project()
    assert "js_workspaces" not in scan and "js_workspace_packages" not in scan
    assert scan["subprojects"] == {"roots": {}, "loose": {}}


# ---------- F5: arrays in exports ----------

@pytest.mark.parametrize("value, expected", [
    ({".": ["./lib/a.js", "./lib/b.js"]}, {".": ["./lib/a.js"]}),
    (["./lib/a.js"], {".": ["./lib/a.js"]}),
    ({".": ["./x.d.ts", {"browser": "./b.js"}, {"default": "./c.js"}, "./d.js"]}, {".": ["./c.js"]}),
    ({"import": ["./a.mjs", "./b.mjs"], "require": "./c.cjs"}, {".": ["./a.mjs", "./c.cjs"]}),
    ({"./sub": [None, "./s.js"]}, {"./sub": ["./s.js"]}),
    ([], {}), ({".": []}, {".": []})])
def test_an_array_in_exports_gives_its_first_entry_that_yields_a_target(value, expected):
    assert _exports(value) == expected


# ---------- F6: Node built-in modules ----------

@pytest.mark.parametrize("imp, builtin", [
    ("events", True), ("fs", True), ("fs/promises", True), ("path", True), ("path/posix", True), ("util/types", True),
    ("test", False)])  # only node:test is the built-in: a bare test names a package
def test_a_bare_name_of_a_node_built_in_is_never_a_workspace_import(imp, builtin):
    index = _index({f"packages/{name}": {"name": name} for name in ("events", "fs", "path", "util", "test")})
    assert (index.package_of(imp, "apps/a.ts") is None) is builtin
    assert (imp in NODE_BUILTIN_MODULES) is builtin


def test_a_subpath_that_is_no_built_in_names_the_workspace_package():
    index = _index({"packages/events": {"name": "events"}})
    assert index.package_of("events/extra", "apps/a.ts") == ("packages/events", "extra")


def test_the_list_of_built_ins_is_node_s():
    assert {"events", "fs", "fs/promises", "child_process", "worker_threads"} <= NODE_BUILTIN_MODULES
    assert not {"test", "sqlite", "sea", "node:fs"} & NODE_BUILTIN_MODULES


# ---------- F10: globs Headrace does not read ----------

def test_a_glob_with_a_class_or_braces_is_reported_once_and_names_nothing(tmp_path, caplog):
    root = write_files(tmp_path, {
        "package.json": {"workspaces": ["packages/[ab]*", "{apps,libs}/*", "tools/*"]},
        "packages/alpha/package.json": {"name": "alpha"}, "packages/alpha/index.js": "",
        "apps/web/package.json": {"name": "web"}, "apps/web/index.js": "",
        "tools/cli/package.json": {"name": "cli"}, "tools/cli/index.js": ""})
    with caplog.at_level(logging.WARNING, logger="headrace"):
        model = js_workspace_model(root, ["packages/alpha/index.js", "apps/web/index.js", "tools/cli/index.js"])
    assert sorted(model["packages"]) == ["tools/cli"]
    assert [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING] == [
        "the workspace glob 'packages/[ab]*' of package.json holds [...] or {...}, which Headrace does not read; it "
        "names no directory",
        "the workspace glob '{apps,libs}/*' of package.json holds [...] or {...}, which Headrace does not read; it "
        "names no directory"]
    assert json.dumps(model["roots"][""]["globs"]) == json.dumps(["packages/[ab]*", "{apps,libs}/*", "tools/*"])
