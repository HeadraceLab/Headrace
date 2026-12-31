"""The scan caches notice a changed grammar.

With tree-sitter in use, the parser name in the key of a cached entry carries a short token of the installed versions of
tree-sitter and of the grammar packages of the tree-sitter extra, so an upgrade, a downgrade, an addition or a removal
of any of them retires the old entries (the incremental cache and the parallel cache). Without tree-sitter the name
stays exactly "regex". The versions come from importlib.metadata, once per process; a package that is not installed
counts as absent, a lookup that returns None or raises counts as unknown, and nothing raises.
"""
import os
import re
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

import pytest

from headrace import ts_languages, ts_worker, tree_sitter_parser
from headrace.scanning import ProjectScanning
from headrace.tree_sitter_parser import TREE_SITTER_AVAILABLE, TSFileResult

import _changelog

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def no_worker(monkeypatch):
    """No test here starts the tree-sitter worker process (so the file runs on any host)"""
    def refuse(*args, **kwargs):
        raise AssertionError("the tree-sitter worker process was asked for")

    monkeypatch.setattr(ts_worker, "get_worker", refuse)
    monkeypatch.setattr(tree_sitter_parser, "get_worker", refuse)
    monkeypatch.setattr(ts_worker.TreeSitterWorker, "__init__", refuse)


class _FakeTreeSitter:
    """Tree-sitter use forced where the environment has none (no worker process is started)"""
    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        return TSFileResult(path=path, language="go", functions=[{"name": "Plain", "line": 3, "length": 9}])


@pytest.fixture
def versions(monkeypatch):
    """Installed versions as the test sets them: {package: version}; a package left out is not installed"""
    installed = {}

    def version(name):
        if name not in installed:
            raise metadata.PackageNotFoundError(name)
        return installed[name]

    monkeypatch.setattr(metadata, "version", version)
    monkeypatch.setattr(ts_languages, "_versions_token", None)

    def use(**packages):
        installed.clear()
        installed.update({name.replace("_", "-"): value for name, value in packages.items()})
        ts_languages._versions_token = None  # a new process
    return use


def go_project(root):
    path = root / "lib" / "lib.go"
    path.parent.mkdir(parents=True)
    path.write_text("package lib\n\nfunc Plain() {\n}\n", encoding="utf-8")
    old = time.time() - 3600
    os.utime(path, (old, old))
    return root


def scanning_with_tree_sitter(root, monkeypatch):
    scanning = ProjectScanning(root, "go", gitignore=None)
    scanning._scanner._ts_parser, scanning._scanner._use_tree_sitter = _FakeTreeSitter(), True
    parses = []
    original = scanning._scanner._parse_file

    def counting(file_path, rel_path):
        parses.append(rel_path)
        return original(file_path, rel_path)

    monkeypatch.setattr(scanning._scanner, "_parse_file", counting)
    return scanning, parses


def test_entries_of_other_grammar_versions_are_not_reused(tmp_path, monkeypatch, versions):
    root = go_project(tmp_path / "proj")
    versions(tree_sitter="0.25.2", tree_sitter_go="0.23.4")
    first, parses = scanning_with_tree_sitter(root, monkeypatch)
    assert first.project_map["functions"]["Plain"]["lines"] == 9
    assert parses == ["lib/lib.go"]
    versions(tree_sitter="0.25.2", tree_sitter_go="0.23.4")
    same, parses = scanning_with_tree_sitter(root, monkeypatch)
    same.project_map
    assert parses == []
    versions(tree_sitter="0.25.2", tree_sitter_go="0.25.0")  # an upgraded grammar
    upgraded, parses = scanning_with_tree_sitter(root, monkeypatch)
    upgraded.project_map
    assert parses == ["lib/lib.go"]


@pytest.mark.parametrize("change", [
    {"tree_sitter": "0.26.0", "tree_sitter_go": "0.23.4"},  # tree-sitter itself upgraded
    {"tree_sitter": "0.25.2", "tree_sitter_go": "0.23.0"},  # a grammar downgraded
    {"tree_sitter": "0.25.2", "tree_sitter_go": "0.23.4", "tree_sitter_swift": "0.7.4"},  # a grammar added
    {"tree_sitter": "0.25.2"},  # a grammar removed
])
def test_any_version_change_retires_the_key(tmp_path, versions, change):
    root = go_project(tmp_path / "proj")
    versions(tree_sitter="0.25.2", tree_sitter_go="0.23.4")
    scanning = ProjectScanning(root, "go", gitignore=None)
    scanning._scanner._use_tree_sitter = True
    before = scanning._entry_key()
    versions(**change)
    assert scanning._entry_key() != before
    versions(tree_sitter="0.25.2", tree_sitter_go="0.23.4")
    assert scanning._entry_key() == before


def test_without_tree_sitter_the_name_stays_regex(tmp_path, versions):
    versions(tree_sitter="0.25.2")
    scanning = ProjectScanning(go_project(tmp_path / "proj"), "go", gitignore=None)
    scanning._scanner._use_tree_sitter = False
    assert scanning._parser_name() == "regex"


def test_the_package_list_equals_the_extra():
    extra = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["optional-dependencies"]
    names = [re.match(r"[A-Za-z0-9._-]+", spec).group(0) for spec in extra["tree-sitter"]]
    assert list(ts_languages.TREE_SITTER_PACKAGES) == names
    assert len(names) == 11


@pytest.mark.parametrize("lookup", ["none", "raises", "absent"])
def test_a_damaged_or_missing_installation_never_raises(monkeypatch, lookup):
    def version(name):
        if name != "tree-sitter-go":
            return "1.0"
        if lookup == "none":
            return None
        if lookup == "raises":
            raise ValueError("damaged metadata")
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", version)
    assert ts_languages.package_version("tree-sitter-go") == ("absent" if lookup == "absent" else "unknown")
    monkeypatch.setattr(ts_languages, "_versions_token", None)
    token = ts_languages.grammar_versions_token()
    assert re.fullmatch(r"[0-9a-f]{12}", token)


def test_unknown_and_absent_differ(monkeypatch):
    tokens = {}
    for lookup in ("none", "absent"):
        def version(name, lookup=lookup):
            if lookup == "absent":
                raise metadata.PackageNotFoundError(name)
            return None
        monkeypatch.setattr(metadata, "version", version)
        monkeypatch.setattr(ts_languages, "_versions_token", None)
        tokens[lookup] = ts_languages.grammar_versions_token()
    assert tokens["none"] != tokens["absent"]


def test_the_token_is_looked_up_once_per_process(monkeypatch):
    calls = []

    def version(name):
        calls.append(name)
        return "1.0"

    monkeypatch.setattr(metadata, "version", version)
    monkeypatch.setattr(ts_languages, "_versions_token", None)
    first = ts_languages.grammar_versions_token()
    assert ts_languages.grammar_versions_token() == first
    assert sorted(calls) == sorted(ts_languages.TREE_SITTER_PACKAGES)


def test_the_real_installation(tmp_path, monkeypatch):
    """With tree-sitter installed, the parser name carries the token of the real versions; without it, the name is
    "regex" and tree-sitter counts as absent"""
    monkeypatch.setattr(ts_languages, "_versions_token", None)
    scanning = ProjectScanning(go_project(tmp_path / "proj"), "go", gitignore=None)
    assert scanning._scanner._use_tree_sitter == TREE_SITTER_AVAILABLE
    if not TREE_SITTER_AVAILABLE:
        assert scanning._parser_name() == "regex"
        assert ts_languages.package_version("tree-sitter") == "absent"
        return
    assert scanning._parser_name().endswith(f"-{ts_languages.grammar_versions_token()}")
    assert ts_languages.package_version("tree-sitter") == metadata.version("tree-sitter")


METADATA_LOADED = "import sys; {}print('importlib.metadata' in sys.modules)"


def _metadata_loaded(env, imports=""):
    """Whether importlib.metadata is loaded in a new interpreter of this environment after the given imports"""
    out = subprocess.run([sys.executable, "-c", METADATA_LOADED.format(imports)], env=env, capture_output=True,
                         text=True, check=True)
    return out.stdout.strip() == "True"


def _src_env(*paths):
    """This environment (its own PYTHONPATH kept) with headrace's source first"""
    kept = [os.environ["PYTHONPATH"]] if os.environ.get("PYTHONPATH") else []
    return dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "src"), *map(str, paths), *kept]))


def test_loading_headrace_does_not_load_the_metadata_machinery():
    """importlib.metadata costs about 8 to 17 ms to import: only a scan with tree-sitter in use pays it. An
    interpreter that loads it at start-up (a .pth file, sitecustomize, a later Python) cannot tell, so the test skips"""
    env = _src_env()
    if _metadata_loaded(env):
        pytest.skip("this interpreter loads importlib.metadata at start-up, before headrace is imported")
    assert not _metadata_loaded(env, "import headrace.scanning, headrace.cli; ")


def test_the_start_up_check_sees_an_interpreter_that_loads_the_module(tmp_path):
    (tmp_path / "sitecustomize.py").write_text("import importlib.metadata\n", encoding="utf-8")
    assert _metadata_loaded(_src_env(tmp_path))


def test_docs_say_the_scan_caches_record_the_grammar_versions():
    phrase = "the installed versions of `tree-sitter` and of the grammar packages of its extra"
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    caching = readme[readme.index("## Caching and scanning"):]
    assert phrase in caching[:caching.index("\n## ", 3)]
    api = next(line for line in (ROOT / "docs" / "API.md").read_text(encoding="utf-8").splitlines()
               if "Entries written by `ProjectScanning` record" in line)
    assert phrase in api
    fixed = _changelog.since("internal 0.1.1", "Fixed")
    assert "grammar" in fixed and "scan caches" in fixed
