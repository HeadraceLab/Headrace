"""What the independent look at line R-C (2026-12-12) found untested or uneven in the one reader of repository files,
held here by behaviour:
- a directory of a manifest's name is a file not used: the reader records it and says it as it says a named pipe, for
  every kind alike (the designer: "a file not used must be named in the result, never dropped in silence");
- a kind whose link must stay inside the project refuses a link whose real path leaves it, and reads one inside;
- a listed source file gone when the scan reads it is raised as not found (it left the project), not a parse_error;
- a Swift module file above 1 MB is not read for its @main;
- a walk without extensions lists no special entry (only the source walks, with extensions, list one);
- the tool's own state and git's files read through the reader keep their caps (the export's is the graph.json cap).

A named pipe here is made in tmp_path and never opened by this test; the reader and the walk only look at it."""
import logging
import os
import sys

import pytest

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="named pipes and symbolic links of POSIX")


# ---------- a directory of a manifest's name: one behaviour for every kind ----------

def _cargo(root):
    from headrace.rust_crates import _read_manifest
    return _read_manifest(root, "")


def _go_mod(root):
    from headrace.go_modules import _read_module_path
    return _read_module_path(root, "")


def _composer(root):
    from headrace.php_composer import _read_manifest
    return _read_manifest(root, "")


def _msbuild(root):
    from headrace.msbuild import _read_bytes
    return _read_bytes(root, "App.csproj")


def _description(root):
    from headrace.r_manifests import DESCRIPTION_LIMIT, _read
    return _read(root, "", "DESCRIPTION", DESCRIPTION_LIMIT, None)  # its words are its row's


def _js_config(root):
    from headrace.js_aliases import _Reader
    return _Reader(root, True)._read("tsconfig.json")


def _js_manifest(root):
    from headrace.js_workspaces import _read
    return _read(root, "package.json")


MANIFESTS = {"Cargo.toml": _cargo, "go.mod": _go_mod, "composer.json": _composer, "App.csproj": _msbuild,
             "DESCRIPTION": _description, "tsconfig.json": _js_config, "package.json": _js_manifest}


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_a_directory_of_a_manifest_name_is_recorded_and_said(tmp_path, caplog, name):
    from headrace.repository_files import recorded_refusals
    (tmp_path / name).mkdir()
    with recorded_refusals() as refusals, caplog.at_level(logging.WARNING, logger="headrace"):
        MANIFESTS[name](tmp_path)
    assert [(r.kind, r.rel) for r in refusals] == [("directory", name)]
    said = [record.getMessage() for record in caplog.records if record.levelno >= logging.WARNING]
    assert any(f"cannot read {name}: not a regular file" in line for line in said), said


@pytest.mark.parametrize("name", sorted(MANIFESTS))
def test_an_absent_manifest_is_neither_recorded_nor_said(tmp_path, caplog, name):
    from headrace.repository_files import recorded_refusals
    with recorded_refusals() as refusals, caplog.at_level(logging.WARNING, logger="headrace"):
        MANIFESTS[name](tmp_path)
    assert (refusals, [r for r in caplog.records if r.levelno >= logging.WARNING]) == ([], [])


# ---------- a kind whose link stays inside the project ----------

@posix_only
def test_an_inside_kind_reads_a_link_inside_and_refuses_one_that_leaves(tmp_path):
    from headrace.repository_files import FILE_KINDS, read_repository_file
    root, outside = tmp_path / "proj", tmp_path / "outside"
    (root / "App.xcodeproj").mkdir(parents=True)
    outside.mkdir()
    (root / "real.pbxproj").write_bytes(b"inside")
    (outside / "real.pbxproj").write_bytes(b"outside")
    (root / "App.xcodeproj" / "in.pbxproj").symlink_to(root / "real.pbxproj")
    (root / "App.xcodeproj" / "out.pbxproj").symlink_to(outside / "real.pbxproj")
    kind = FILE_KINDS["pbxproj"]
    assert read_repository_file(root, "App.xcodeproj/in.pbxproj", kind).data == b"inside"
    refused = read_repository_file(root, "App.xcodeproj/out.pbxproj", kind)
    assert (refused.data, getattr(refused.refusal, "kind", None)) == (None, "link_outside")


# ---------- a listed source file gone when the scan reads it ----------

def test_a_listed_file_gone_at_the_read_is_raised_as_not_found(tmp_path, monkeypatch):
    from headrace import scanner
    path = tmp_path / "gone.py"
    path.write_text("def f():\n    return 1\n", encoding="utf-8")
    real = scanner.read_repository_file

    def vanishing(root, rel, kind, **options):  # the file leaves between the scan's stat and its read
        if os.path.exists(rel):
            os.unlink(rel)
        return real(root, rel, kind, **options)

    monkeypatch.setattr(scanner, "read_repository_file", vanishing)
    with pytest.raises(FileNotFoundError):
        scanner.ProjectScanner(str(tmp_path), gitignore=None)._parse_file(path, "gone.py")


# ---------- a Swift module file above 1 MB ----------

def _swift_main(root, padding: int) -> bool:
    from types import SimpleNamespace
    from headrace.checkers.coverage_languages import _CoverageLanguages
    (root / "App.swift").write_text("@main\nstruct App {\n    static func main() {}\n}\n" + "//" + "x" * padding + "\n",
                                    encoding="utf-8")
    swift = SimpleNamespace(owner=lambda rel: "App", module_files=lambda key: ["App.swift"])
    return _CoverageLanguages._swift_program_module(SimpleNamespace(project_path=root, _swift_programs={}), "App.swift",
                                                    swift)


def test_a_swift_module_file_above_one_mb_is_not_read_for_its_main(tmp_path):
    (tmp_path / "small").mkdir()
    (tmp_path / "large").mkdir()
    assert _swift_main(tmp_path / "small", 10) is True
    assert _swift_main(tmp_path / "large", 1 << 20) is False


# ---------- a walk without extensions ----------

@pytest.mark.skipif(not hasattr(os, "mkfifo") or sys.platform == "win32", reason="no named pipes on this system")
def test_only_a_walk_with_extensions_lists_a_special_entry(tmp_path):
    from headrace.source_walk import walk_source_files
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    os.mkfifo(tmp_path / "b.py")
    assert walk_source_files(tmp_path, None, gitignore=None) == ["a.py"]
    assert walk_source_files(tmp_path, {".py"}, gitignore=None) == ["a.py", "b.py"]


# ---------- the tool's own state and git's files keep their caps ----------

def test_a_previous_export_over_the_cap_of_a_graph_json_is_not_read(tmp_path, monkeypatch):
    import json
    from headrace import repository_files
    from headrace.sync import GENERATOR, DataSync
    path = tmp_path / "graph.json"
    path.write_text(json.dumps({"graph": {"generator": GENERATOR}}), encoding="utf-8")
    assert DataSync.is_previous_export(path) is True
    small = repository_files.FILE_KINDS["graph_export"]._replace(cap=16)
    monkeypatch.setitem(repository_files.FILE_KINDS, "graph_export", small)
    assert DataSync.is_previous_export(path) is False


@posix_only
def test_a_previous_export_that_is_a_link_is_not_read(tmp_path):
    import json
    from headrace.sync import GENERATOR, DataSync
    (tmp_path / "real.json").write_text(json.dumps({"graph": {"generator": GENERATOR}}), encoding="utf-8")
    (tmp_path / "graph.json").symlink_to(tmp_path / "real.json")
    assert DataSync.is_previous_export(tmp_path / "graph.json") is False


def test_the_caps_of_the_moved_readers_are_those_they_had():
    from headrace.baseline_file import MAX_BASELINE_BYTES
    from headrace.gitignore_patterns import MAX_FILE_BYTES
    from headrace.hooks import MAX_HOOK_BYTES
    from headrace.project_roots import _POINTER_MAX_BYTES
    from headrace.repository_files import FILE_KINDS
    from headrace.trend import MAX_HISTORY_BYTES
    assert (MAX_HISTORY_BYTES, MAX_HOOK_BYTES, _POINTER_MAX_BYTES) == (4 << 20, 1 << 20, 4096)
    assert FILE_KINDS["baseline"].cap == MAX_BASELINE_BYTES == 64 << 20
    assert FILE_KINDS["gitignore"].cap == MAX_FILE_BYTES + 1  # the head: one byte more tells a file cut at the cap
    assert FILE_KINDS["graph_export"].cap == FILE_KINDS["graph_json_validate"].cap


def test_a_git_pointer_over_its_cap_is_none_and_one_line_is_read(tmp_path):
    from headrace.project_roots import _pointer
    (tmp_path / "small").write_text("gitdir: /x/y\n", encoding="utf-8")
    (tmp_path / "large").write_text("gitdir: " + "x" * 5000 + "\n", encoding="utf-8")
    assert (_pointer(tmp_path / "small"), _pointer(tmp_path / "large")) == ("gitdir: /x/y", None)


# ---------- the cache key: not a file of the repository (it stays on its own reader, the lead's word of 17:35) ----------

def test_the_key_directory_does_not_depend_on_the_project(tmp_path, monkeypatch):
    """The key lies in the user's cache directory: no project, working directory or rules value chooses it"""
    from headrace.cache_keys import cache_key_dir
    monkeypatch.delenv("HEADRACE_KEY_DIR", raising=False)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    places = set()
    for project in ("one", "two"):
        (tmp_path / project).mkdir()
        monkeypatch.chdir(tmp_path / project)
        places.add(cache_key_dir())
    assert len(places) == 1 and not any(str(place).startswith(str(tmp_path / "one")) for place in places)


@pytest.mark.skipif(sys.platform == "win32" or not hasattr(os, "geteuid"), reason="owner and mode of POSIX")
def test_a_key_a_repository_ships_is_not_used_even_where_the_variable_points_into_it(tmp_path, monkeypatch):
    """Only HEADRACE_KEY_DIR, which the person sets, can put the key inside a project. A key file a checkout brings
    there has the mode a checkout gives (0644), so it is refused and the disk cache is not trusted"""
    from headrace import cache_keys
    key_dir = tmp_path / "proj" / "keys"
    key_dir.mkdir(parents=True)
    (key_dir / cache_keys.CACHE_KEY_NAME).write_bytes(b"k" * cache_keys.CACHE_KEY_BYTES)
    os.chmod(key_dir / cache_keys.CACHE_KEY_NAME, 0o644)
    monkeypatch.setenv("HEADRACE_KEY_DIR", str(key_dir))
    monkeypatch.setattr(cache_keys, "_KEYS", {})
    assert cache_keys.cache_key() is None


# ---------- the moved readers keep their link rule (no link) ----------

@posix_only
def test_a_baseline_that_is_a_link_cannot_be_read_as_a_symlink(tmp_path):
    from headrace.baseline_file import BaselineError, read_baseline
    (tmp_path / "real.json").write_text("{}", encoding="utf-8")
    (tmp_path / "baseline.json").symlink_to(tmp_path / "real.json")
    with pytest.raises(BaselineError) as raised:
        read_baseline(tmp_path, "baseline.json")
    assert str(raised.value) == "cannot be read (a symlink or a path through one)"


@posix_only
def test_a_hook_that_is_a_link_is_not_taken_for_headraces(tmp_path):
    from headrace.hooks import HOOK_MARKER_LINE, GitHooks
    marker = "# headrace managed hook v1"
    assert HOOK_MARKER_LINE.fullmatch(marker)
    text = f"#!/bin/sh\n{marker}\nexit 0\n"
    (tmp_path / "pre-commit").write_text(text, encoding="utf-8")
    (tmp_path / "real-hook").write_text(text, encoding="utf-8")
    (tmp_path / "post-commit").symlink_to(tmp_path / "real-hook")
    assert (GitHooks._is_ours(tmp_path / "pre-commit"), GitHooks._is_ours(tmp_path / "post-commit")) == (True, False)


@posix_only
def test_a_gitignore_that_is_a_link_is_not_read(tmp_path):
    from headrace.gitignore import GitignoreIndex
    (tmp_path / "plain").mkdir()
    (tmp_path / "plain" / ".gitignore").write_text("secret\n", encoding="utf-8")
    (tmp_path / "linked").mkdir()
    (tmp_path / "real-ignore").write_text("secret\n", encoding="utf-8")
    (tmp_path / "linked" / ".gitignore").symlink_to(tmp_path / "real-ignore")
    assert GitignoreIndex(tmp_path / "plain").ignores_path("secret") is True
    assert GitignoreIndex(tmp_path / "linked").ignores_path("secret") is False
    # the index looks with lstat first; the reader's kind refuses the link too, for one swapped in after that look
    from headrace.repository_files import FILE_KINDS, read_repository_file
    read = read_repository_file(tmp_path / "linked", ".gitignore", FILE_KINDS["gitignore"])
    assert (read.data, getattr(read.refusal, "kind", None)) == (None, "link")
