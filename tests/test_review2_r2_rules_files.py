"""Round-2 residual fixes R2R-1 / R2R-3 / R2R-6: code-file detection has a single source (consistent with the language detection in check_file),
used by both the pre-commit command and the hook template; edge cases of language detection; test-directory case and .mts/.cts test files."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import Headrace, cli
from headrace.checkers import base
from headrace.checkers.base import is_test_path, language_for_path
from headrace.checkers.coverage import TestCoverageChecker as CoverageChecker
from headrace.cli_commands import _is_code_file
from headrace.hooks import GitHooks, PRE_COMMIT_SCRIPT

SRC = Path(__file__).resolve().parent.parent / "src"
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid", "GIT_CONFIG_NOSYSTEM": "1"}
LAYER_RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: ["repositories"]
  - name: repositories
    pattern: "src/repositories/**"
    forbidden_dependencies: []
"""
ALL_SOURCE_EXTENSIONS = base.PYTHON_EXTENSIONS + base.JAVASCRIPT_EXTENSIONS + base.TYPESCRIPT_EXTENSIONS


def git(repo, *args):
    env = os.environ.copy()
    env.update(GIT_ENV)
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, env=env, check=True)


def run(argv, monkeypatch, capsys, cwd):
    monkeypatch.chdir(cwd)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    out = capsys.readouterr()
    return code, out.out + out.err


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    (root / ".headrace").mkdir(parents=True)
    (root / ".headrace" / "rules.yaml").write_text(LAYER_RULES, encoding="utf-8")
    (root / "src" / "views").mkdir(parents=True)
    (root / "src" / "repositories").mkdir(parents=True)
    git(root, "init", "-q")
    return root


# ---------- R2R-3 edge cases of language detection ----------

@pytest.mark.parametrize("path, project_language, expected", [
    ("gui.pyw", "python", "python"),
    ("tools/gui.PYW", "javascript", "python"),
    ("a.py.", "python", "python"),
    ("a.py ", "javascript", "python"),
    ("a.py. . ", "python", "python"),
    ("web/app.ts..", "python", "typescript"),
    ("web/app.mjs ", "python", "javascript"),
    ("README.md", "python", None),
    ("data.json", "javascript", None),
    ("Makefile", "python", None),
    ("notes.md.", "python", None),
])
def test_language_detection_edge_cases(path, project_language, expected):
    assert language_for_path(path, project_language) == expected


@pytest.mark.parametrize("name", ["tools/gui.pyw", "pkg/a.py.", "pkg/a.py "])
def test_python_variants_are_parsed_and_checked(tmp_path, name):
    guard = Headrace(str(tmp_path))
    broken = guard.check_new_code(name, "def f(:\n")
    assert "parse_error" in [v.type for v in broken.violations]
    assert broken.go_ahead is False
    named = guard.check_new_code(name, "def BadName():\n    pass\n")
    assert "naming" in [v.type for v in named.violations]


@pytest.mark.parametrize("name, content", [("README.md", "# T\n(\n"), ("data.json", "{\n"), ("LICENSE", "(\n")])
def test_unknown_extensions_still_get_no_code_checks(tmp_path, name, content):
    result = Headrace(str(tmp_path)).check_new_code(name, content)
    assert result.go_ahead is True and result.violations == []


# ---------- R2R-1 code-file detection has a single source ----------

@pytest.mark.parametrize("path", ["a.mjs", "b.cjs", "c.mts", "d.cts", "e.pyi", "f.pyw", "G.PY", "src/x.tsx", "h.py."])
def test_cli_code_file_filter_accepts_every_source_extension(path):
    assert _is_code_file(path) is True


@pytest.mark.parametrize("path", ["readme.md", "data.json", "style.css", "Makefile", "image.png"])
def test_cli_code_file_filter_rejects_non_sources(path):
    assert _is_code_file(path) is False


def test_cli_code_file_filter_follows_language_detection():
    for ext in ALL_SOURCE_EXTENSIONS:
        assert _is_code_file("pkg/mod" + ext) is True, ext
    # Source files of other languages are judged by the project language (consistent with check_file)
    assert _is_code_file("main.go", "go") is True
    assert _is_code_file("main.go", "python") is False
    for path in ("x.php", "x.rs", "x.md", "x.pyx", "x.mjs", "x.pyw"):
        for language in ("python", "javascript", "php", "rust"):
            assert _is_code_file(path, language) is (language_for_path(path, language) is not None), (path, language)


def _stage_bad_sources(repo: Path):
    (repo / "src" / "repositories" / "repo.mjs").write_text("export const r = 1;\n", encoding="utf-8")
    (repo / "src" / "views" / "a.mjs").write_text("import { r } from '../repositories/repo.mjs';\n", encoding="utf-8")
    (repo / "src" / "views" / "b.cts").write_text("const r = require('../repositories/repo.mjs');\n",
                                                 encoding="utf-8")
    (repo / "stubs.pyi").write_text("def f(:\n", encoding="utf-8")
    (repo / "gui.pyw").write_text("def f(:\n", encoding="utf-8")
    git(repo, "add", "-A")
    return ["src/views/a.mjs", "src/views/b.cts", "stubs.pyi", "gui.pyw"]


def test_pre_commit_checks_all_source_extensions(repo, monkeypatch, capsys):
    bad = _stage_bad_sources(repo)
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    for path in bad:
        assert path in out, (path, out)


def _force_git_config(monkeypatch, key, value):
    """Independent of the user's own git config: pin one setting through environment variables"""
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", key)
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", value)


def test_pre_commit_checks_non_ascii_paths(repo, monkeypatch, capsys):
    # By default (core.quotePath=true) git quotes and escapes non-ASCII paths; that must not make a file look missing and get skipped
    _force_git_config(monkeypatch, "core.quotePath", "true")
    # CJK fixture: a non-ASCII file name, which git quotes and escapes under core.quotePath=true
    (repo / "模块.py").write_text("def f(:\n", encoding="utf-8")
    git(repo, "add", "-A")
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "模块.py" in out


def test_pre_commit_checks_renamed_files(repo, monkeypatch, capsys):
    # With rename detection on by default, a renamed and modified file has status R and must be checked too
    _force_git_config(monkeypatch, "diff.renames", "true")
    body = "".join(f"def fine_{i}():\n    return {i}\n\n" for i in range(20))
    (repo / "old.py").write_text(body, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--no-verify", "-m", "init")
    git(repo, "mv", "old.py", "new.py")
    (repo / "new.py").write_text(body + "def broken(:\n", encoding="utf-8")
    git(repo, "add", "-A")
    assert git(repo, "diff", "--cached", "--name-status").stdout.startswith("R")
    code, out = run(["pre-commit", "--staged"], monkeypatch, capsys, repo)
    assert code == 1, out
    assert "new.py" in out


def _template_namespace():
    namespace = {"__name__": "headrace_hook"}
    exec(compile(PRE_COMMIT_SCRIPT, "pre-commit", "exec"), namespace)
    return namespace


def test_hook_template_uses_the_shared_code_file_rule(monkeypatch):
    # The hook delegates to cli_commands.run_pre_commit (the same implementation as pre-commit --staged), so code-file detection is the shared _is_code_file
    from headrace import cli_commands
    calls = []
    monkeypatch.setattr(cli_commands, "run_pre_commit", lambda staged: calls.append(staged) or 0)
    assert _template_namespace()["main"]() == 0
    assert calls == [True]
    for ext in ALL_SOURCE_EXTENSIONS:
        assert _is_code_file("pkg/mod" + ext, "python") is True, ext
        assert _is_code_file("pkg/mod" + ext.upper(), "python") is True, ext
    assert _is_code_file("main.go", "go") is True
    assert _is_code_file("README.md", "python") is False


def test_hook_template_fallback_covers_the_same_extensions(monkeypatch):
    # The hook no longer carries its own, possibly stale, extension table: when the shared implementation cannot be imported, it blocks the commit instead of guessing a pass (FA-21)
    namespace = _template_namespace()
    assert "FALLBACK_CODE_EXTENSIONS" not in namespace
    monkeypatch.setitem(sys.modules, "headrace.cli_commands", None)
    monkeypatch.delenv("HEADRACE_HOOK_LENIENT", raising=False)
    assert namespace["main"]() == 1


@pytest.mark.skipif(sys.platform == "win32", reason="relies on shebang execution")
def test_installed_hook_blocks_all_source_extensions(repo):
    GitHooks(str(repo)).install(["pre-commit"])
    bad = _stage_bad_sources(repo)
    # CJK fixture: a non-ASCII file name, which the installed hook must report like any other
    (repo / "模块.py").write_text("def f(:\n", encoding="utf-8")
    git(repo, "add", "-A")
    env = os.environ.copy()
    env.update(GIT_ENV)
    env["PYTHONPATH"] = str(SRC)
    result = subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "x"], capture_output=True, text=True,
                            env=env)
    output = result.stdout + result.stderr
    assert result.returncode != 0, output
    for path in bad + ["模块.py"]:
        assert path in output, (path, output)


# ---------- R2R-6 test-directory case and .mts/.cts ----------

@pytest.mark.parametrize("path", ["Tests/test_x.py", "TEST/helper.py", "src/__TESTS__/a.js", "Spec/b.js",
                                  "pkg/Tests/unit/helper.py"])
def test_test_directories_match_case_insensitively(path):
    assert is_test_path(path) is True


COVERAGE_FILES = [
    "pkg/engine.py", "Tests/test_engine.py",
    "pkg/loader.py", "pkg/TEST/unit/test_loader.py",
    "web/api.mts", "web/api.test.mts",
    "web/util.cts", "__tests__/util.spec.cts",
    "web/page.ts", "Spec/page.spec.mts",
    "pkg/orphan.py", "web/orphan.mts",
]


@pytest.fixture
def coverage_project(tmp_path):
    for f in COVERAGE_FILES:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x = 1\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize("path, language", [
    ("pkg/engine.py", "python"), ("pkg/loader.py", "python"),
    ("web/api.mts", "typescript"), ("web/util.cts", "typescript"), ("web/page.ts", "typescript"),
])
def test_tests_are_found_in_any_case_and_for_mts_cts(coverage_project, path, language):
    assert CoverageChecker(coverage_project, language, gitignore=None).check(path) == []


@pytest.mark.parametrize("path, language", [("pkg/orphan.py", "python"), ("web/orphan.mts", "typescript")])
def test_sources_without_tests_are_still_flagged(coverage_project, path, language):
    assert [v.type for v in CoverageChecker(coverage_project, language, gitignore=None).check(path)] == ["test_presence"]


def test_expected_test_names_include_mts_and_cts():
    names = CoverageChecker.expected_test_names("api.ts")
    assert {"api.test.mts", "api.spec.cts", "api.test.ts"} <= names
