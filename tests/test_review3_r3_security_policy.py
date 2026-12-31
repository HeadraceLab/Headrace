"""R3S-1: safe_write may write only ordinary code files (allowlist), and writes only when all four conditions hold, even with force=True.

a. the file name must pass checkers.base.is_code_file; extra extensions can be added by hand in .headrace/enforcement.json under
   "safe_write": {"allow_extensions": [...]};
b. neither the literal path nor the resolved relative path may contain a component starting with ".";
c. an existing target with any execute bit set is not overwritten; new files get no execute bits;
for d/e, see test_review3_r3_security_bypass.py.
"""
import json
import os
import stat

import pytest

from headrace import Headrace
from headrace import enforcement as enforcement_module
from headrace.enforcement import EnforcementLayer
from headrace.tools.enforcement_tools import SafeWriteTool

GOOD = "def good_name():\n    return 1\n"
POSIX = pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.setattr(enforcement_module, "_global_enforcement", None)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    return root


def _symlink(link, target, is_dir=False):
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(str(target), str(link), target_is_directory=is_dir)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links cannot be created on this platform")


def _tree(project):
    return sorted(p.relative_to(project).as_posix() for p in project.rglob("*"))


def _assert_rejected(result):
    assert result["success"] is False, result
    assert result["action"] == "rejected", result
    assert "error" in result, result


def _allow(project, extensions):
    cfg = project / ".headrace" / "enforcement.json"
    cfg.parent.mkdir(exist_ok=True)
    cfg.write_text(json.dumps({"safe_write": {"allow_extensions": extensions}}), encoding="utf-8")


# ---------- a. Extension allowlist ----------

NON_CODE = ["notes.md", "config/app.yaml", "data/info.json", "Makefile", "scripts/run.sh",
            "tools/hooks/pre-commit", "tools/missing.gitconfig", "pkg/fast.pyx", "pkg/mod.py.bak",
            "pkg/mod.py:stream"]


class TestExtensionWhitelist:
    @pytest.mark.parametrize("force", [False, True])
    @pytest.mark.parametrize("target", NON_CODE)
    def test_non_code_file_rejected(self, project, target, force):
        before = _tree(project)
        result = EnforcementLayer(str(project)).safe_write(target, "x = 1\n", force=force)
        _assert_rejected(result)
        assert _tree(project) == before

    def test_rejection_message_explains_how_to_relax(self, project):
        result = EnforcementLayer(str(project)).safe_write("docs/notes.md", "notes\n", force=True)
        _assert_rejected(result)
        assert "code file" in result["error"]
        assert ".headrace/enforcement.json" in result["error"] and "allow_extensions" in result["error"]
        assert str(project) not in result["error"]

    def test_existing_non_code_file_not_overwritten(self, project):
        readme = project / "README.md"
        readme.write_text("original\n", encoding="utf-8")
        result = SafeWriteTool().execute_tool(Headrace(str(project)),
                                              {"file_path": "README.md", "content": "rewritten\n"})
        _assert_rejected(result)
        assert readme.read_text(encoding="utf-8") == "original\n"

    @pytest.mark.parametrize("target", ["pkg/mod.py", "pkg/types.pyi", "web/app.js", "web/app.mjs", "web/app.ts",
                                        "web/view.tsx", "web/MOD.PY", "deep/a/b/c/mod.py"])
    def test_code_files_still_writable(self, project, target):
        result = EnforcementLayer(str(project)).safe_write(target, "x = 1\n", force=True)
        assert result["success"] is True, result
        assert (project / target).read_text(encoding="utf-8") == "x = 1\n"

    def test_code_file_through_mcp_still_checked_and_written(self, project):
        result = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": "pkg/mod.py", "content": GOOD})
        assert result["success"] is True and result["action"] == "written", result
        assert (project / "pkg" / "mod.py").read_text(encoding="utf-8") == GOOD

    def test_project_language_source_files(self, tmp_path):
        rust = tmp_path / "rs"
        rust.mkdir()
        (rust / "Cargo.toml").write_text("[package]\nname = 'x'\n", encoding="utf-8")
        result = EnforcementLayer(str(rust)).safe_write("src/main.rs", "fn main() {}\n", force=True)
        assert result["success"] is True, result

    def test_other_language_source_not_a_code_file_here(self, project):
        _assert_rejected(EnforcementLayer(str(project)).safe_write("src/main.rs", "fn main() {}\n", force=True))
        assert not (project / "src").exists()

    def test_symlink_with_code_name_to_non_code_target(self, project):
        target = project / "tools" / "deploy.sh"
        target.parent.mkdir()
        target.write_text("echo ok\n", encoding="utf-8")
        _symlink(project / "deploy.py", os.path.join("tools", "deploy.sh"))
        _assert_rejected(EnforcementLayer(str(project)).safe_write("deploy.py", "x = 1\n", force=True))
        assert target.read_text(encoding="utf-8") == "echo ok\n"


class TestAllowExtensions:
    def test_human_can_allow_more_extensions(self, project):
        _allow(project, [".md", "yaml"])
        layer = EnforcementLayer(str(project))
        for target in ("docs/guide.md", "docs/README.MD", "config/app.yaml"):
            result = layer.safe_write(target, "x\n", force=True)
            assert result["success"] is True, (target, result)
        _assert_rejected(layer.safe_write("notes.txt", "x\n", force=True))

    def test_allowed_extension_over_mcp(self, project):
        _allow(project, [".md"])
        result = SafeWriteTool().execute_tool(Headrace(str(project)), {"file_path": "docs/guide.md",
                                                                            "content": "# notes\n"})
        assert result["success"] is True, result

    @pytest.mark.parametrize("entries", [[""], ["."], [" "], [None, 3], "md", {"x": 1}, [".md/", "../x"]])
    def test_extensionless_and_invalid_entries_never_allow(self, project, entries):
        _allow(project, entries)
        layer = EnforcementLayer(str(project))
        for target in ("Makefile", "tools/hooks/pre-commit", "notes.txt"):
            _assert_rejected(layer.safe_write(target, "x\n", force=True))

    def test_malformed_config_allows_nothing_extra(self, project):
        cfg = project / ".headrace" / "enforcement.json"
        cfg.parent.mkdir()
        cfg.write_text("{not json", encoding="utf-8")
        _assert_rejected(EnforcementLayer(str(project)).safe_write("docs/guide.md", "x\n", force=True))

    def test_allow_list_does_not_lift_other_conditions(self, project):
        _allow(project, [".md", ".sh"])
        script = project / "scripts" / "run.sh"
        script.parent.mkdir()
        script.write_text("echo ok\n", encoding="utf-8")
        os.chmod(script, 0o755)
        layer = EnforcementLayer(str(project))
        _assert_rejected(layer.safe_write(".github/README.md", "x\n", force=True))
        if os.name == "posix":
            _assert_rejected(layer.safe_write("scripts/run.sh", "echo pwned\n", force=True))
            assert script.read_text(encoding="utf-8") == "echo ok\n"

    def test_caller_cannot_widen_the_allow_list(self, project):
        _allow(project, [".md"])
        guard = Headrace(str(project))
        payload = json.dumps({"safe_write": {"allow_extensions": [".sh", ".gitconfig"]}})
        _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": ".headrace/enforcement.json",
                                                              "content": payload}))
        assert json.loads((project / ".headrace" / "enforcement.json").read_text(encoding="utf-8")) == {
            "safe_write": {"allow_extensions": [".md"]}}
        _assert_rejected(SafeWriteTool().execute_tool(guard, {"file_path": "run.sh", "content": "echo x\n"}))


# ---------- b. Hidden components ----------

HIDDEN = [".gitignore", ".gitattributes", ".github/workflows/ci.py", ".husky/pre_commit.js", ".githooks/helper.py",
          "pkg/.hidden/mod.py", ".eslintrc.js", "src/.config/x.ts", "vendor/lib/.git/hooks/x.py",
          "pkg/.hidden/../mod.py", "​.github/x.py", ".headrace/notes.py"]


class TestHiddenComponents:
    @pytest.mark.parametrize("force", [False, True])
    @pytest.mark.parametrize("target", HIDDEN)
    def test_hidden_component_rejected(self, project, target, force):
        _allow(project, [".gitignore", ".gitattributes"])
        before = _tree(project)
        result = EnforcementLayer(str(project)).safe_write(target, "x = 1\n", force=force)
        _assert_rejected(result)
        assert _tree(project) == before

    def test_link_to_hidden_dir_rejected(self, project):
        secret = project / ".secret"
        secret.mkdir()
        _symlink(project / "alias", ".secret", is_dir=True)
        _assert_rejected(EnforcementLayer(str(project)).safe_write("alias/mod.py", GOOD, force=True))
        assert list(secret.iterdir()) == []

    def test_hidden_link_to_normal_dir_rejected(self, project):
        real = project / "real"
        real.mkdir()
        _symlink(project / ".link", "real", is_dir=True)
        _assert_rejected(EnforcementLayer(str(project)).safe_write(".link/mod.py", GOOD, force=True))
        assert list(real.iterdir()) == []

    def test_absolute_path_inside_project(self, project):
        _assert_rejected(EnforcementLayer(str(project)).safe_write(str(project / ".github" / "x.py"), GOOD, force=True))
        result = EnforcementLayer(str(project)).safe_write(str(project / "pkg" / "x.py"), GOOD, force=True)
        assert result["success"] is True, result

    def test_project_under_hidden_parent_still_writable(self, tmp_path):
        root = tmp_path / ".cache" / "proj"
        root.mkdir(parents=True)
        (root / "pyproject.toml").write_text("", encoding="utf-8")
        result = EnforcementLayer(str(root)).safe_write("pkg/mod.py", GOOD, force=True)
        assert result["success"] is True, result


# ---------- c. Executable files ----------

@POSIX
class TestExecutableTargets:
    @pytest.mark.parametrize("force", [False, True])
    @pytest.mark.parametrize("mode", [0o755, 0o744, 0o654, 0o645, 0o700])
    def test_executable_target_not_overwritten(self, project, mode, force):
        tool = project / "scripts" / "tool.py"
        tool.parent.mkdir()
        tool.write_text(GOOD, encoding="utf-8")
        os.chmod(tool, mode)
        result = EnforcementLayer(str(project)).safe_write("scripts/tool.py", GOOD + "\n", force=force)
        _assert_rejected(result)
        assert "executable" in result["error"]
        assert tool.read_text(encoding="utf-8") == GOOD
        assert stat.S_IMODE(os.stat(tool).st_mode) == mode

    def test_link_to_executable_target_rejected(self, project):
        tool = project / "scripts" / "tool.py"
        tool.parent.mkdir()
        tool.write_text(GOOD, encoding="utf-8")
        os.chmod(tool, 0o755)
        _symlink(project / "run.py", os.path.join("scripts", "tool.py"))
        _assert_rejected(EnforcementLayer(str(project)).safe_write("run.py", "x = 1\n", force=True))
        assert tool.read_text(encoding="utf-8") == GOOD

    def test_new_file_has_no_execute_bits(self, project):
        old = os.umask(0)
        try:
            result = EnforcementLayer(str(project)).safe_write("pkg/new.py", GOOD, force=True)
        finally:
            os.umask(old)
        assert result["success"] is True, result
        assert stat.S_IMODE(os.stat(project / "pkg" / "new.py").st_mode) & 0o111 == 0

    def test_non_executable_file_overwritten_with_mode_kept(self, project):
        mod = project / "pkg" / "mod.py"
        mod.parent.mkdir()
        mod.write_text(GOOD, encoding="utf-8")
        os.chmod(mod, 0o640)
        result = EnforcementLayer(str(project)).safe_write("pkg/mod.py", GOOD + "\n", force=True)
        assert result["success"] is True, result
        assert mod.read_text(encoding="utf-8") == GOOD + "\n"
        assert stat.S_IMODE(os.stat(mod).st_mode) == 0o640

    def test_executable_check_also_over_mcp(self, project):
        tool = project / "tool.py"
        tool.write_text(GOOD, encoding="utf-8")
        os.chmod(tool, 0o755)
        _assert_rejected(SafeWriteTool().execute_tool(Headrace(str(project)),
                                                      {"file_path": "tool.py", "content": GOOD + "\n"}))
        assert tool.read_text(encoding="utf-8") == GOOD


def test_schema_says_only_code_files():
    description = SafeWriteTool().get_schema()["description"]
    assert "code files" in description
