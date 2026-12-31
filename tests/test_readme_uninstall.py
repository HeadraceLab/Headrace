"""How to remove Headrace (E2E P-005).

The GUIDE has an "Uninstall" section: `headrace hooks uninstall` first, while Headrace is still installed, then the
uninstall command of the tool that installed it (pip, pipx, uv tool), and what stays on disk and where: the project's
`.headrace/`, the per-user key file `cache-key` and its location, and the egg-info an install from the checkout leaves
there. When the package is already gone, the messages of the pre-commit and post-commit hooks for a Headrace they cannot
import also say how to remove the hooks.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

from headrace.hooks import GitHooks, HOOKS_REMOVAL, POST_COMMIT_SCRIPT, PRE_COMMIT_SCRIPT

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^#{{1,2}} |\Z)", README, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


def test_the_readme_has_an_uninstall_section_with_the_hooks_first():
    """Mutant: the section lists the package uninstall before headrace hooks uninstall"""
    section = _section("Uninstall")
    hooks = section.index("headrace hooks uninstall")
    for command in ("pip uninstall headrace", "pipx uninstall headrace", "uv tool uninstall headrace"):
        assert hooks < section.index(command), command


def test_the_uninstall_section_names_what_stays_on_disk():
    """Mutant: the checkout's virtual environment of the Install step, `.venv/`, is not named (the text at 992f53e4;
    review R11, F14)"""
    section = _section("Uninstall")
    for item in ("`.venv/`", "`.headrace/`", "`cache-key`", "`HEADRACE_KEY_DIR`", "`~/Library/Caches/headrace`", "`~/.cache/headrace`",
                 "`%LOCALAPPDATA%\\headrace`", "`src/headrace.egg-info/`"):
        assert item in section, item


def test_the_uninstall_section_lists_every_file_headrace_writes_in_dot_headrace():
    """Final check L6: the bullet on the project's .headrace/ directory names the sync marker that headrace sync and
    auto-sensing write and the two files of the Python team API as well. Mutant: the bullet as it was, without
    `.sync_marker`, `team_rules.json` and `rule_history.json`"""
    bullet = next(line for line in _section("Uninstall").splitlines() if line.startswith("- the project's `.headrace/`"))
    for item in ("`rules.yaml`", "`enforcement.json`", "`cache/`", "`graph.json`", "`.sync_marker`",
                 "`team_rules.json`", "`rule_history.json`"):
        assert item in bullet, item


def test_the_uninstall_section_says_how_to_remove_the_hooks_once_the_package_is_gone():
    """The hooks live in the directory Git uses, which core.hooksPath or a linked worktree moves (review R7, F13).
    Mutant: the section names `.git/hooks/pre-commit` (the text at 992f53e4)"""
    section = _section("Uninstall")
    assert ("the `pre-commit` and `post-commit` files in the hooks directory (`git rev-parse --git-path hooks`; "
            "`.git/hooks` by default)") in section
    assert "`.git/hooks/pre-commit`" not in section
    assert "`<hook>.headrace-backup`" in section


def _hook_code(template=PRE_COMMIT_SCRIPT):
    script = GitHooks.render_script(template)
    return script.split("<<'HEADRACE_HOOK'\n", 1)[1].rsplit("\nHEADRACE_HOOK\n", 1)[0]


def _run_without_headrace(tmp_path, code):
    """The hook's Python code run by an interpreter that cannot import Headrace (the pip path of S21)"""
    empty = tmp_path / "no-headrace"
    (empty / "headrace").mkdir(parents=True, exist_ok=True)
    (empty / "headrace" / "__init__.py").write_text("raise ModuleNotFoundError(\"No module named 'headrace'\", "
                                                  "name='headrace')\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k not in ("HEADRACE_HOOK_LENIENT", "HEADRACE_HOOKS_DIR")}
    env["PYTHONPATH"] = str(empty)
    return subprocess.run([sys.executable, "-"], input=code, capture_output=True, text=True, cwd=tmp_path, env=env)


def test_the_post_commit_cannot_import_message_says_how_to_remove_the_hooks(tmp_path):
    """`git commit --no-verify` after `pip uninstall` runs only the post-commit hook, so its message names the ways to
    remove the hooks as well, as the Uninstall section says of every commit (review R8, F3, F12). Mutant: the
    post-commit message keeps its one line (the text at 992f53e4)"""
    result = _run_without_headrace(tmp_path, _hook_code(POST_COMMIT_SCRIPT))
    assert result.returncode == 0, result.stderr
    assert result.stderr.splitlines() == [
        "⚠️ headrace post-commit: cannot import (ModuleNotFoundError: No module named 'headrace'), graph.json was not "
        "exported",
        HOOKS_REMOVAL.format(hooks_dir=".git/hooks")]


def test_the_cannot_import_message_says_how_to_remove_the_hooks(tmp_path):
    """The pip path of S21: the interpreter is there, the package is not. Mutant: the message keeps only the reinstall
    and HEADRACE_HOOK_LENIENT=1 ways out (the text at 79fd735a)"""
    empty = tmp_path / "no-headrace"
    (empty / "headrace").mkdir(parents=True)
    (empty / "headrace" / "__init__.py").write_text("raise ModuleNotFoundError(\"No module named 'headrace'\", "
                                                  "name='headrace')\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "HEADRACE_HOOK_LENIENT"}
    env["PYTHONPATH"] = str(empty)
    result = subprocess.run([sys.executable, "-"], input=_hook_code(), capture_output=True, text=True, cwd=tmp_path,
                            env=env)
    lines = result.stderr.splitlines()
    assert result.returncode == 1, result.stderr
    assert lines[0].startswith("headrace pre-commit: cannot import the checker (ModuleNotFoundError")
    assert lines[1].startswith("  interpreter used by the hook: ")
    assert lines[2] == HOOKS_REMOVAL.format(hooks_dir=".git/hooks")   # run without the wrapper: the default directory
    assert lines[3].startswith("  commit blocked: install headrace and its dependencies in this interpreter")
