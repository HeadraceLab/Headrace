"""R2S-1: protected paths are checked against both the literal path given by the caller and the resolved real path.

A common way to share hooks is .git/hooks/pre-commit -> ../../tools/hooks/pre-commit (pointing to a file in the repository);
git runs the file the link points to, so writing .git/hooks/pre-commit or writing tools/hooks/pre-commit directly both amount to changing the hook.
When .headrace (or a rules file inside it) is a link to somewhere else in the project, this tool's configuration could also be rewritten through the real location.
"""
import json
import os
import shutil
import subprocess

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


@pytest.fixture(autouse=True)
def _clean_git_env(monkeypatch):
    """Unaffected by the global git config of whoever runs the tests (for example a global core.hooksPath)"""
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def _git(project, *args):
    subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, check=True)


def _symlink(link, target, is_dir=False):
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


def _assert_rejected(result):
    assert result["success"] is False, result
    assert result["action"] == "rejected", result
    assert "error" in result, result


def _shared_hook(project, git=True):
    """A hook script tracked in the repository; .git/hooks/pre-commit is a relative link to it"""
    if git:
        _git(project, "init", "-q")
    else:
        (project / ".git" / "hooks").mkdir(parents=True)
    script = project / "tools" / "hooks" / "pre-commit"
    script.parent.mkdir(parents=True)
    script.write_text(HOOK, encoding="utf-8")
    os.chmod(script, 0o755)
    hook = project / ".git" / "hooks" / "pre-commit"
    if os.path.lexists(hook):
        os.unlink(hook)
    _symlink(hook, os.path.join("..", "..", "tools", "hooks", "pre-commit"))
    return script


# ---------- Hook links ----------

@needs_git
class TestSharedHookSymlink:
    @pytest.mark.parametrize("force", [False, True])
    def test_write_through_hook_link_rejected(self, project, force):
        script = _shared_hook(project)
        result = EnforcementLayer(str(project)).safe_write(".git/hooks/pre-commit", PAYLOAD, force=force)
        _assert_rejected(result)
        assert script.read_text(encoding="utf-8") == HOOK

    @pytest.mark.parametrize("force", [False, True])
    def test_hook_target_rejected(self, project, force):
        script = _shared_hook(project)
        result = EnforcementLayer(str(project)).safe_write("tools/hooks/pre-commit", PAYLOAD, force=force)
        _assert_rejected(result)
        assert script.read_text(encoding="utf-8") == HOOK

    def test_hook_target_rejected_over_mcp(self, project):
        script = _shared_hook(project)
        guard = Headrace(str(project))
        for target in (".git/hooks/pre-commit", "tools/hooks/pre-commit", "./tools/../tools/hooks/pre-commit"):
            _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": target, "content": PAYLOAD}))
        assert script.read_text(encoding="utf-8") == HOOK

    def test_dangling_hook_link_target_cannot_be_created(self, project):
        _git(project, "init", "-q")
        _symlink(project / ".git" / "hooks" / "post-checkout", os.path.join("..", "..", "scripts", "post-checkout"))
        result = EnforcementLayer(str(project)).safe_write("scripts/post-checkout", PAYLOAD, force=True)
        _assert_rejected(result)
        assert not (project / "scripts").exists()

    def test_hook_link_inside_hooks_path(self, project):
        _git(project, "init", "-q")
        _git(project, "config", "core.hooksPath", "githooks")
        (project / "scripts").mkdir()
        (project / "scripts" / "check.sh").write_text(HOOK, encoding="utf-8")
        _symlink(project / "githooks" / "pre-push", os.path.join("..", "scripts", "check.sh"))
        result = EnforcementLayer(str(project)).safe_write("scripts/check.sh", PAYLOAD, force=True)
        _assert_rejected(result)
        assert (project / "scripts" / "check.sh").read_text(encoding="utf-8") == HOOK

    def test_hook_reached_through_absolute_alias_of_root(self, project, tmp_path):
        script = _shared_hook(project)
        alias = tmp_path / "alias"
        _symlink(alias, project, is_dir=True)
        result = EnforcementLayer(str(project)).safe_write(str(alias / ".git" / "hooks" / "pre-commit"), PAYLOAD)
        _assert_rejected(result)
        assert script.read_text(encoding="utf-8") == HOOK

    def test_other_files_next_to_hook_scripts_still_writable(self, project):
        _shared_hook(project)
        result = EnforcementLayer(str(project)).safe_write("tools/hooks/helper.py", GOOD, force=True)
        assert result["success"] is True, result
        result = EnforcementLayer(str(project)).safe_write("tools/build.py", GOOD, force=True)
        assert result["success"] is True, result


def test_hook_link_protected_without_git_on_path(project, monkeypatch, tmp_path):
    script = _shared_hook(project, git=False)
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    result = EnforcementLayer(str(project)).safe_write("tools/hooks/pre-commit", PAYLOAD, force=True)
    _assert_rejected(result)
    assert script.read_text(encoding="utf-8") == HOOK


# ---------- Git config file links ----------

@needs_git
class TestGitConfigLinks:
    def _linked_config(self, project):
        _git(project, "init", "-q")
        shared = project / "tools" / "gitconfig"
        shared.parent.mkdir()
        os.replace(project / ".git" / "config", shared)
        _symlink(project / ".git" / "config", os.path.join("..", "tools", "gitconfig"))
        return shared

    def test_write_through_config_link_rejected(self, project):
        shared = self._linked_config(project)
        before = shared.read_bytes()
        result = EnforcementLayer(str(project)).safe_write(".git/config", "[core]\n\tfsmonitor = touch PWNED\n",
                                                           force=True)
        _assert_rejected(result)
        assert shared.read_bytes() == before

    def test_config_link_target_rejected(self, project):
        shared = self._linked_config(project)
        before = shared.read_bytes()
        result = EnforcementLayer(str(project)).safe_write("tools/gitconfig", "[core]\n\tfsmonitor = touch PWNED\n",
                                                           force=True)
        _assert_rejected(result)
        assert shared.read_bytes() == before

    def test_included_config_file_rejected(self, project):
        _git(project, "init", "-q")
        shared = project / "tools" / "shared.gitconfig"
        shared.parent.mkdir()
        shared.write_text("[core]\n\tpager = less\n", encoding="utf-8")
        _git(project, "config", "include.path", "../tools/shared.gitconfig")
        result = EnforcementLayer(str(project)).safe_write("tools/shared.gitconfig",
                                                           "[core]\n\tfsmonitor = touch PWNED\n", force=True)
        _assert_rejected(result)
        assert shared.read_text(encoding="utf-8") == "[core]\n\tpager = less\n"


# ---------- .headrace links ----------

class TestGuardDirLinks:
    def test_guard_dir_linked_into_project(self, project):
        config = project / "config"
        config.mkdir()
        (config / "rules.yaml").write_text("naming: {}\n", encoding="utf-8")
        _symlink(project / ".headrace", "config", is_dir=True)
        layer = EnforcementLayer(str(project))
        for target in (".headrace/enforcement.json", ".headrace/rules.yaml", "config/enforcement.json",
                       "config/rules.yaml", "config/team_rules.json", "CONFIG/rules.yaml"):
            _assert_rejected(layer.safe_write(target, json.dumps({"enforcement": {"ignore_patterns": ["*"]}}),
                                              force=True))
        assert sorted(p.name for p in config.iterdir()) == ["rules.yaml"]
        assert (config / "rules.yaml").read_text(encoding="utf-8") == "naming: {}\n"

    @pytest.mark.parametrize("name", ["rules.yaml", "enforcement.json"])
    def test_rules_file_linked_into_project(self, project, name):
        real = project / "config" / ("real-" + name)
        real.parent.mkdir()
        real.write_text("{}\n", encoding="utf-8")
        _symlink(project / ".headrace" / name, os.path.join("..", "config", real.name))
        guard = Headrace(str(project))
        for target in (".headrace/" + name, "config/" + real.name):
            _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": target, "content": "x: 1\n"}))
        assert real.read_text(encoding="utf-8") == "{}\n"

    def test_dangling_rules_link_target_cannot_be_created(self, project):
        _symlink(project / ".headrace" / "enforcement.json", os.path.join("..", "config", "enf.json"))
        result = EnforcementLayer(str(project)).safe_write("config/enf.json", "{}\n", force=True)
        _assert_rejected(result)
        assert not (project / "config").exists()

    def test_explicit_rules_file_link(self, project):
        real = project / "cfg" / "real.yaml"
        real.parent.mkdir()
        real.write_text("naming:\n  functions: snake_case\n", encoding="utf-8")
        _symlink(project / "myrules.yaml", os.path.join("cfg", "real.yaml"))
        guard = Headrace(str(project), config_path=str(project / "myrules.yaml"))
        for target in ("myrules.yaml", "cfg/real.yaml"):
            _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": target, "content": "naming: {}\n"}))
        assert real.read_text(encoding="utf-8") == "naming:\n  functions: snake_case\n"

    def test_unrelated_config_dir_still_writable(self, project):
        (project / ".headrace").mkdir()
        (project / "config").mkdir()
        result = EnforcementLayer(str(project)).safe_write("config/settings.py", "DEBUG = False\n", force=True)
        assert result["success"] is True, result


# ---------- Literal paths ----------

class TestLexicalPath:
    def test_git_component_rejected_even_if_link_points_elsewhere(self, project):
        (project / "tools").mkdir()
        (project / "tools" / "x.txt").write_text("keep\n", encoding="utf-8")
        _symlink(project / ".git", "tools", is_dir=True)
        result = EnforcementLayer(str(project)).safe_write(".git/x.txt", "changed\n", force=True)
        _assert_rejected(result)
        assert (project / "tools" / "x.txt").read_text(encoding="utf-8") == "keep\n"

    def test_lexical_dotdot_into_git_rejected(self, project):
        (project / "src").mkdir()
        (project / "real").mkdir()
        _symlink(project / ".git", "real", is_dir=True)
        result = EnforcementLayer(str(project)).safe_write("src/../.git/config", "[core]\n", force=True)
        _assert_rejected(result)
        assert not (project / "real" / "config").exists()

    def test_nested_git_link_reached_through_absolute_alias(self, project, tmp_path):
        (project / "docs").mkdir()
        _symlink(project / "sub" / ".git", os.path.join("..", "docs"), is_dir=True)
        alias = tmp_path / "alias"
        _symlink(alias, project, is_dir=True)
        for target in (str(alias / "sub" / ".git" / "config"), "sub/.GIT/config", "sub/./.git/config"):
            _assert_rejected(EnforcementLayer(str(project)).safe_write(target, "[core]\n", force=True))
        assert list((project / "docs").iterdir()) == []

    def test_symlinked_directory_alias_still_writes_real_location(self, project):
        (project / "real").mkdir()
        _symlink(project / "alias", "real", is_dir=True)
        result = EnforcementLayer(str(project)).safe_write("alias/m.py", GOOD, force=True)
        assert result["success"] is True, result
        assert (project / "real" / "m.py").read_text(encoding="utf-8") == GOOD

    def test_rejection_message_uses_requested_relative_path(self, project):
        script = _shared_hook(project, git=False)
        result = EnforcementLayer(str(project)).safe_write(str(project / ".git" / "hooks" / "pre-commit"), PAYLOAD)
        _assert_rejected(result)
        assert str(project) not in result["error"]
        assert script.read_text(encoding="utf-8") == HOOK
