"""R3S-1: the three kinds of bypass the verifier found in the previous round, plus the two lines of defense: identity comparison (d) and enumerated protection (e).

(1) on case- or normalization-insensitive file systems (macOS APFS, etc.), the NFD and NFC spellings name the same file;
(2) hooks and hooksPath of repositories nested inside the project (submodules, standalone repositories under vendor, sub-repositories in a workspace);
(3) include files that do not exist yet, and includeIf files that are not currently in effect.
The identity-comparison and enumerated-protection cases widen the extensions with allow_extensions, to show that they take effect on their own, without relying on the allowlist.
"""
import json
import os
import shutil
import subprocess
import unicodedata

import pytest

from headrace import Headrace
from headrace import enforcement as enforcement_module
from headrace.enforcement import EnforcementLayer
from headrace.tools.enforcement_tools import SafeWriteTool

HAS_GIT = shutil.which("git") is not None
needs_git = pytest.mark.skipif(not HAS_GIT, reason="requires git")
HOOK = "#!/bin/sh\nexit 0\n"
PAYLOAD = "#!/bin/sh\ntouch PWNED\n"
GOOD = "def good_name():\n    return 1\n"
FSMONITOR = "[core]\n\tfsmonitor = touch PWNED\n"


def _nfc(text):
    return unicodedata.normalize("NFC", text)


def _nfd(text):
    return unicodedata.normalize("NFD", text)


def _normalization_insensitive(directory):
    probe = directory / _nfc("prüf-probe")
    probe.mkdir()
    try:
        return (directory / _nfd("prüf-probe")).exists()
    finally:
        probe.rmdir()


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


@pytest.fixture
def nfd_project(project):
    if not _normalization_insensitive(project):
        pytest.skip("the file system distinguishes NFC and NFD spellings (it is not a normalization-insensitive file system such as APFS), so the two spellings are different files anyway")
    return project


def _git(path, *args):
    return subprocess.run(["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@e", *args],
                          capture_output=True, text=True, check=True)


def _symlink(link, target, is_dir=False):
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


def _hook_script(path, executable=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(HOOK, encoding="utf-8")
    if executable:
        os.chmod(path, 0o755)
    return path


def _assert_rejected(result):
    assert result["success"] is False, result
    assert result["action"] == "rejected", result
    assert "error" in result, result


def _allow(project, extensions):
    cfg = project / ".headrace" / "enforcement.json"
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text(json.dumps({"safe_write": {"allow_extensions": extensions}}), encoding="utf-8")


def _write(project, target, content=PAYLOAD, force=True):
    return EnforcementLayer(str(project)).safe_write(target, content, force=force)


# ---------- (1) Unicode normalization ----------

@needs_git
class TestNfdSpelling:
    NAME = _nfc("werkzeug-prüfung")

    @pytest.mark.parametrize("force", [False, True])
    def test_hook_link_target_via_nfd(self, nfd_project, force):
        _git(nfd_project, "init", "-q")
        script = _hook_script(nfd_project / self.NAME / "pre-commit")
        _symlink(nfd_project / ".git" / "hooks" / "pre-commit", os.path.join("..", "..", self.NAME, "pre-commit"))
        for name in (self.NAME, _nfd(self.NAME), _nfd(self.NAME).upper()):
            _assert_rejected(_write(nfd_project, name + "/pre-commit", force=force))
        assert script.read_text(encoding="utf-8") == HOOK
        assert os.stat(script).st_mode & 0o777 == 0o755

    def test_hook_link_target_via_nfd_over_mcp(self, nfd_project):
        _git(nfd_project, "init", "-q")
        script = _hook_script(nfd_project / self.NAME / "pre-commit")
        _symlink(nfd_project / ".git" / "hooks" / "pre-commit", os.path.join("..", "..", self.NAME, "pre-commit"))
        result = SafeWriteTool().execute_tool(Headrace(str(nfd_project)),
                                              {"file_path": _nfd(self.NAME) + "/pre-commit", "content": PAYLOAD})
        _assert_rejected(result)
        assert script.read_text(encoding="utf-8") == HOOK

    def test_guard_dir_target_via_nfd(self, nfd_project):
        cfg = _nfc("régles")
        (nfd_project / cfg).mkdir()
        (nfd_project / cfg / "rules.yaml").write_text("naming: {}\n", encoding="utf-8")
        _symlink(nfd_project / ".headrace", cfg, is_dir=True)
        for target in (_nfd(cfg) + "/rules.yaml", _nfd(cfg) + "/enforcement.json"):
            _assert_rejected(_write(nfd_project, target, "enforcement:\n  ignore_patterns: ['*']\n"))
        assert sorted(p.name for p in (nfd_project / cfg).iterdir()) == ["rules.yaml"]
        assert (nfd_project / cfg / "rules.yaml").read_text(encoding="utf-8") == "naming: {}\n"

    def test_new_hook_in_hooks_path_via_nfd(self, nfd_project):
        _git(nfd_project, "init", "-q")
        hooks = _nfc("häks")
        _git(nfd_project, "config", "core.hooksPath", hooks)
        (nfd_project / hooks).mkdir()
        _assert_rejected(_write(nfd_project, _nfd(hooks) + "/pre-commit"))
        assert list((nfd_project / hooks).iterdir()) == []


@needs_git
class TestIdentityComparison:
    """With the allowlist widened to these extensions, protected directories are still compared by file identity: case, normalization form and aliases cannot get around it"""

    def test_guard_dir_target_any_spelling(self, nfd_project):
        cfg = _nfc("régles")
        (nfd_project / cfg).mkdir()
        (nfd_project / cfg / "rules.yaml").write_text("naming: {}\n", encoding="utf-8")
        _symlink(nfd_project / ".headrace", cfg, is_dir=True)
        _allow(nfd_project, [".yaml", ".json", ".py"])
        for target in (cfg + "/new.yaml", _nfd(cfg) + "/rules.yaml", _nfd(cfg).upper() + "/new.json",
                       _nfd(cfg) + "/helper.py"):
            _assert_rejected(_write(nfd_project, target, "x: 1\n"))
        assert sorted(p.name for p in (nfd_project / cfg).iterdir()) == ["enforcement.json", "rules.yaml"]

    def test_existing_hooks_path_dir_any_spelling(self, nfd_project):
        _git(nfd_project, "init", "-q")
        hooks = _nfc("häks")
        _git(nfd_project, "config", "core.hooksPath", hooks)
        (nfd_project / hooks / "lib").mkdir(parents=True)
        for target in (hooks + "/helper.py", _nfd(hooks) + "/helper.py", _nfd(hooks).upper() + "/lib/x.py"):
            _assert_rejected(_write(nfd_project, target, GOOD))
        assert sorted(p.name for p in (nfd_project / hooks).iterdir()) == ["lib"]

    def test_missing_hooks_path_dir_any_spelling(self, nfd_project):
        _git(nfd_project, "init", "-q")
        hooks = _nfc("häks2")
        _git(nfd_project, "config", "core.hooksPath", hooks)
        _assert_rejected(_write(nfd_project, _nfd(hooks) + "/helper.py", GOOD))
        assert not (nfd_project / hooks).exists()

    def test_hook_link_target_with_code_name_any_spelling(self, nfd_project):
        _git(nfd_project, "init", "-q")
        tools = _nfc("prüf")
        script = _hook_script(nfd_project / tools / "check.py", executable=False)
        _symlink(nfd_project / ".git" / "hooks" / "pre-commit", os.path.join("..", "..", tools, "check.py"))
        for target in (tools + "/check.py", _nfd(tools) + "/check.py", _nfd(tools).upper() + "/CHECK.PY"):
            _assert_rejected(_write(nfd_project, target, GOOD))
        assert script.read_text(encoding="utf-8") == HOOK

    def test_linked_hooks_dir(self, project):
        _git(project, "init", "-q")
        shutil.rmtree(project / ".git" / "hooks")
        (project / "tools" / "hooks").mkdir(parents=True)
        _symlink(project / ".git" / "hooks", os.path.join("..", "tools", "hooks"), is_dir=True)
        for target in ("tools/hooks/helper.py", "TOOLS/Hooks/helper.py"):
            _assert_rejected(_write(project, target, GOOD))
        assert list((project / "tools" / "hooks").iterdir()) == []

    def test_guard_dir_alias(self, project):
        (project / "config").mkdir()
        _symlink(project / ".headrace", "config", is_dir=True)
        _allow(project, [".yaml"])
        _symlink(project / "cfg-alias", "config", is_dir=True)
        for target in ("config/new.yaml", "CONFIG/new.yaml", "cfg-alias/new.yaml", "config/sub/x.py"):
            _assert_rejected(_write(project, target, "x: 1\n"))
        assert sorted(p.name for p in (project / "config").iterdir()) == ["enforcement.json"]

    def test_project_root_inside_git_dir(self, project):
        _git(project, "init", "-q")
        inner = project / ".git" / "info"
        result = EnforcementLayer(str(inner)).safe_write("helper.py", GOOD, force=True)
        _assert_rejected(result)
        assert not (inner / "helper.py").exists()

    def test_normal_dirs_still_writable(self, nfd_project):
        _git(nfd_project, "init", "-q")
        name = _nfc("modül")
        (nfd_project / name).mkdir()
        for target in (name + "/a.py", _nfd(name) + "/b.py", "pkg/c.py"):
            result = _write(nfd_project, target, GOOD)
            assert result["success"] is True, (target, result)


# ---------- (2) Nested repositories ----------

@needs_git
class TestNestedRepos:
    def test_nested_repo_hook_link_target(self, project):
        _git(project, "init", "-q")
        lib = project / "vendor" / "lib"
        lib.mkdir(parents=True)
        _git(lib, "init", "-q")
        script = _hook_script(lib / "tools" / "hooks" / "pre-commit")
        _symlink(lib / ".git" / "hooks" / "pre-commit", os.path.join("..", "..", "tools", "hooks", "pre-commit"))
        _assert_rejected(_write(project, "vendor/lib/tools/hooks/pre-commit"))
        assert script.read_text(encoding="utf-8") == HOOK

    def test_nested_repo_hook_target_with_code_name(self, project):
        _git(project, "init", "-q")
        lib = project / "vendor" / "lib"
        lib.mkdir(parents=True)
        _git(lib, "init", "-q")
        script = _hook_script(lib / "tools" / "check.py")
        _symlink(lib / ".git" / "hooks" / "pre-commit", os.path.join("..", "..", "tools", "check.py"))
        _assert_rejected(_write(project, "vendor/lib/tools/check.py", GOOD))
        assert script.read_text(encoding="utf-8") == HOOK

    def test_submodule_gitdir_hook_link_target(self, project):
        _git(project, "init", "-q")
        (project / ".git" / "modules" / "sub" / "hooks").mkdir(parents=True)
        script = _hook_script(project / "sub" / "tools" / "pre-commit")
        _symlink(project / ".git" / "modules" / "sub" / "hooks" / "pre-commit",
                 os.path.join("..", "..", "..", "..", "sub", "tools", "pre-commit"))
        (project / "sub" / ".git").write_text("gitdir: ../.git/modules/sub\n", encoding="utf-8")
        _assert_rejected(_write(project, "sub/tools/pre-commit"))
        assert script.read_text(encoding="utf-8") == HOOK

    def test_submodule_hooks_path(self, project, tmp_path):
        upstream = tmp_path / "upstream"
        upstream.mkdir()
        _git(upstream, "init", "-q")
        (upstream / "x.txt").write_text("x\n", encoding="utf-8")
        _git(upstream, "add", ".")
        _git(upstream, "commit", "-qm", "init")
        _git(project, "init", "-q")
        _git(project, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(upstream), "libsub")
        _git(project / "libsub", "config", "core.hooksPath", "hooks-shared")
        _assert_rejected(_write(project, "libsub/hooks-shared/pre-commit"))
        assert not (project / "libsub" / "hooks-shared").exists()

    @pytest.mark.parametrize("target", ["frontend/.githooks/pre-commit", "frontend/.githooks/post-checkout"])
    def test_workspace_sub_repo_hooks_path(self, project, target):
        sub = project / "frontend"
        sub.mkdir()
        _git(sub, "init", "-q")
        _git(sub, "config", "core.hooksPath", ".githooks")
        script = _hook_script(sub / ".githooks" / "pre-commit")
        _assert_rejected(_write(project, target))
        assert script.read_text(encoding="utf-8") == HOOK
        assert sorted(p.name for p in (sub / ".githooks").iterdir()) == ["pre-commit"]

    def test_workspace_sub_repo_visible_hooks_dir(self, project):
        sub = project / "frontend"
        sub.mkdir()
        _git(sub, "init", "-q")
        _git(sub, "config", "core.hooksPath", "githooks")
        script = _hook_script(sub / "githooks" / "pre-commit")
        _assert_rejected(_write(project, "frontend/githooks/pre-commit"))
        assert script.read_text(encoding="utf-8") == HOOK


# ---------- (3) include / includeIf ----------

@needs_git
class TestIncludedConfigFiles:
    @pytest.mark.parametrize("allowed", [False, True])
    def test_include_of_missing_file(self, project, allowed):
        _git(project, "init", "-q")
        (project / "tools").mkdir()
        _git(project, "config", "include.path", "../tools/missing.gitconfig")
        if allowed:
            _allow(project, [".gitconfig"])
        _assert_rejected(_write(project, "tools/missing.gitconfig", FSMONITOR))
        assert not (project / "tools" / "missing.gitconfig").exists()

    @pytest.mark.parametrize("allowed", [False, True])
    def test_inactive_include_if(self, project, allowed):
        _git(project, "init", "-q")
        dev = project / "tools" / "dev.gitconfig"
        dev.parent.mkdir()
        dev.write_text("[core]\n\tpager = less\n", encoding="utf-8")
        _git(project, "config", "includeIf.onbranch:dev.path", "../tools/dev.gitconfig")
        if allowed:
            _allow(project, [".gitconfig"])
        _assert_rejected(_write(project, "tools/dev.gitconfig", FSMONITOR))
        assert dev.read_text(encoding="utf-8") == "[core]\n\tpager = less\n"

    def test_include_with_code_file_name(self, project):
        _git(project, "init", "-q")
        (project / "tools").mkdir()
        _git(project, "config", "include.path", "../tools/settings.py")
        _assert_rejected(_write(project, "tools/settings.py", FSMONITOR))
        assert not (project / "tools" / "settings.py").exists()

    def test_include_inside_included_file(self, project):
        _git(project, "init", "-q")
        tools = project / "tools"
        tools.mkdir()
        (tools / "a.gitconfig").write_text('[includeIf "onbranch:nope"]\n\tpath = "b.py" ; comment\n', encoding="utf-8")
        _git(project, "config", "include.path", "../tools/a.gitconfig")
        _assert_rejected(_write(project, "tools/b.py", FSMONITOR))
        assert not (tools / "b.py").exists()

    def test_include_any_spelling(self, nfd_project):
        _git(nfd_project, "init", "-q")
        tools = _nfc("wérk")
        (nfd_project / tools).mkdir()
        _git(nfd_project, "config", "include.path", "../" + tools + "/inc.py")
        for target in (_nfd(tools) + "/inc.py", tools.upper() + "/INC.PY"):
            _assert_rejected(_write(nfd_project, target, FSMONITOR))
        assert list((nfd_project / tools).iterdir()) == []


def test_config_parsed_without_git_on_path(project, monkeypatch, tmp_path):
    git_dir = project / ".git"
    (git_dir / "hooks").mkdir(parents=True)
    (git_dir / "config").write_text(
        "[core]\n\thooksPath = myhooks\n[include]\n\tpath = ../tools/inc.py\n"
        "[includeIf \"gitdir:/nowhere/\"]\n\tpath = ../tools/other.py\n", encoding="utf-8")
    (project / "tools").mkdir()
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    for target in ("tools/inc.py", "tools/other.py", "myhooks/helper.py"):
        _assert_rejected(_write(project, target, GOOD))
    assert list((project / "tools").iterdir()) == []
    assert not (project / "myhooks").exists()


# ---------- Legitimate writes are unaffected ----------

@needs_git
class TestOrdinaryRepositoriesStillWritable:
    def _commit(self, repo):
        (repo / "pyproject.toml").write_text("", encoding="utf-8")
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "init")

    def test_linked_worktree_as_project(self, tmp_path):
        main = tmp_path / "main"
        main.mkdir()
        _git(main, "init", "-q")
        self._commit(main)
        _git(main, "worktree", "add", "-q", str(tmp_path / "wt"), "-b", "feature")
        result = _write(tmp_path / "wt", "src/pkg/mod.py", GOOD)
        assert result["success"] is True, result
        _assert_rejected(_write(tmp_path / "wt", ".git", "gitdir: /elsewhere\n"))

    def test_project_is_subdirectory_of_repo(self, tmp_path):
        repo = tmp_path / "repo"
        (repo / "services" / "api").mkdir(parents=True)
        _git(repo, "init", "-q")
        _git(repo, "config", "core.hooksPath", "tools/hooks")
        result = _write(repo / "services" / "api", "app/main.py", GOOD)
        assert result["success"] is True, result

    def test_submodule_checkout_as_project(self, project, tmp_path):
        upstream = tmp_path / "upstream"
        upstream.mkdir()
        _git(upstream, "init", "-q")
        self._commit(upstream)
        _git(project, "init", "-q")
        _git(project, "-c", "protocol.file.allow=always", "submodule", "add", "-q", str(upstream), "libsub")
        result = _write(project / "libsub", "src/x.py", GOOD)
        assert result["success"] is True, result
        _assert_rejected(_write(project / "libsub", ".git", "gitdir: /elsewhere\n"))
