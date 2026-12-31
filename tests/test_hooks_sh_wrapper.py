"""The installed hooks are a small POSIX sh wrapper around their Python code (E2E P-002).

After `pipx uninstall` or `uv tool uninstall`, the interpreter a hook's shebang named was gone, so git itself failed
with "cannot exec" on every commit, no Headrace text ran and HEADRACE_HOOK_LENIENT=1 had no effect. Every hook is now
`#!/bin/sh` with the marker line `# headrace managed hook v1` (the line earlier versions look for, so they still manage
these hooks) and the format line `# headrace hook format v3 (sh wrapper)`; it names the interpreter of the installation
in one single-quoted assignment and hands the hook's Python code to it on standard input. When that interpreter is
gone, the wrapper prints a Headrace message on standard error (Headrace's Python is gone, so Headrace was probably
uninstalled; how to remove the hooks), honours HEADRACE_HOOK_LENIENT=1 and otherwise blocks the commit (the pre-commit
hook exits 1; the post-commit hook cannot block a commit, so it warns and exits 0). Python reading its program from
standard input puts the working directory first on sys.path; the hook drops it, so modules at the root of the user's
project cannot shadow Headrace or its dependencies. Every hook whose second line is `# headrace managed hook v` and a version number is
this tool's, those of the earlier format (a Python script whose shebang is the interpreter) and the v2 hooks of an
earlier development build among them: `hooks status` lists them, `hooks uninstall` removes them, and `hooks install`
replaces them without a backup.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from headrace.hooks import (BACKUP_SUFFIX, GitHooks, HOOK_MARKER, INTERPRETER_GONE, POST_COMMIT_SCRIPT,
                          PRE_COMMIT_SCRIPT)

from _hooks_sh_wrapper import needs_sh, GONE_PRE, _commit
from _hooks_sh_wrapper import git_env, repo  # noqa: F401  (pytest fixtures)

import _changelog

V1_MARKER = "# headrace managed hook v1"
FORMAT_LINE = "# headrace hook format v3 (sh wrapper)"


# A hook as Headrace 0.1.1 (79fd735a) installed it: the shebang is the interpreter, the second line the v1 marker
V1_HOOK = ("#!/opt/venv/bin/python3\n"
           f"{V1_MARKER}\n"
           '"""\nheadrace pre-commit hook\n"""\n'
           "import sys\n"
           "sys.exit(0)\n")
# The same version's form for an interpreter path with whitespace
V1_SH_HOOK = (f"#!/bin/sh\n{V1_MARKER}\nexec \"/opt/my py/python3\" - \"$@\" <<'HEADRACE_HOOK'\n"
              + V1_HOOK.split("\n", 1)[1] + "\nHEADRACE_HOOK\n")
# The head of the wrapper an earlier development build (929d7c9f) installed with `# headrace managed hook v2` on line 2;
# such hooks exist on test machines
V2_HOOK = ("#!/bin/sh\n"
           "# headrace managed hook v2\n"
           "# Runs the Python code below with the interpreter of the Headrace installation that installed it\n"
           "headrace_python='/opt/venv/bin/python3'\n"
           "exec \"$headrace_python\" - \"$@\" <<'HEADRACE_HOOK'\n"
           "# headrace managed hook v2\n"
           "import sys\n"
           "sys.exit(0)\n"
           "HEADRACE_HOOK\n")


def _hooks_dir(repo):  # noqa: F811  (the fixture)
    path = repo / ".git" / "hooks"
    path.mkdir(exist_ok=True)
    return path


def _install_with_interpreter(repo, monkeypatch, interpreter):  # noqa: F811  (the fixture)
    """headrace hooks install, run by an interpreter at the given path"""
    with monkeypatch.context() as patched:
        patched.setattr(sys, "executable", str(interpreter))
        result = GitHooks(str(repo)).install()
    assert result["success"] is True, result
    return result


# ---------- the shape ----------

@pytest.mark.parametrize("interpreter", ["/opt/venv/bin/python3", "/opt/my tools/python3"], ids=["plain", "spaces"])
@pytest.mark.parametrize("template", [PRE_COMMIT_SCRIPT, POST_COMMIT_SCRIPT], ids=["pre", "post"])
def test_every_hook_is_a_sh_wrapper_that_names_its_interpreter_once(interpreter, template):
    """Line 2 is `# headrace managed hook v1`, the exact line earlier versions of Headrace look for, so they still list,
    replace and remove the hooks; line 3 marks the wrapper format (review R6, F4, F23). Mutants: an interpreter path
    without whitespace goes into the shebang (the form of 0.1.1); line 2 carries v2 (the form of 929d7c9f, a user
    hook to 0.1.1)"""
    lines = GitHooks.render_script(template, interpreter).splitlines()
    assert lines[0] == "#!/bin/sh"
    assert lines[1] == HOOK_MARKER == V1_MARKER
    assert lines[2] == FORMAT_LINE
    assert f"headrace_python='{interpreter}'" in lines
    assert "exec \"$headrace_python\" - \"$@\" <<'HEADRACE_HOOK'" in lines


@pytest.mark.parametrize("template", [PRE_COMMIT_SCRIPT, POST_COMMIT_SCRIPT], ids=["pre", "post"])
def test_the_hook_carries_only_the_current_marker_line(template):
    """The wrapper's line 2 and the first line of the Python code are the marker line; no other marker line is left
    over. Mutant: the templates keep a v2 marker line, which render_script then writes below the v1 one"""
    lines = GitHooks.render_script(template, "/opt/venv/bin/python3").splitlines()
    assert [i for i, line in enumerate(lines) if "managed hook" in line] == [1, lines.index("exec \"$headrace_python\" - "
                                                                                 "\"$@\" <<'HEADRACE_HOOK'") + 1]
    assert lines[1] == lines[lines.index("exec \"$headrace_python\" - \"$@\" <<'HEADRACE_HOOK'") + 1] == HOOK_MARKER


@needs_sh
def test_the_interpreter_path_is_quoted_for_sh(tmp_path):
    """Spaces, a single quote, $ and a backquote reach the message unchanged. Mutant: the path is written in double
    quotes, where sh expands $HOME and the backquote"""
    gone = tmp_path / "it's $HOME `x`" / "python3"
    hook = tmp_path / "pre-commit"
    hook.write_text(GitHooks.render_script(PRE_COMMIT_SCRIPT, str(gone)), encoding="utf-8")
    result = subprocess.run(["sh", str(hook)], capture_output=True, text=True, cwd=tmp_path,
                            env={**os.environ, "HEADRACE_HOOK_LENIENT": "1"})
    assert result.returncode == 0, result.stderr
    assert result.stderr.splitlines()[0] == GONE_PRE[0].format(python=gone.as_posix())


def test_a_windows_interpreter_path_is_written_with_forward_slashes(monkeypatch):
    """Git for Windows runs hooks through its sh; the path is written with forward slashes, as before"""
    monkeypatch.setattr(sys, "platform", "win32")
    drive = "C" + ":"
    script = GitHooks.render_script(PRE_COMMIT_SCRIPT, drive + "\\Program Files\\Python312\\python.exe")
    assert f"headrace_python='{drive}/Program Files/Python312/python.exe'" in script.splitlines()


@pytest.mark.parametrize("platform", ["darwin", "linux"])
def test_a_backslash_in_a_posix_interpreter_path_is_kept(monkeypatch, platform):
    """On macOS and Linux a backslash is an ordinary character of a file name (review R5, F2). Mutant: backslashes are
    written as / on every platform"""
    monkeypatch.setattr(sys, "platform", platform)
    script = GitHooks.render_script(PRE_COMMIT_SCRIPT, "/opt/envs/back\\slash/venv/bin/python")
    assert "headrace_python='/opt/envs/back\\slash/venv/bin/python'" in script.splitlines()


@needs_sh
@pytest.mark.skipif(sys.platform == "win32", reason="a backslash is a path separator on Windows")
def test_the_hook_runs_an_interpreter_whose_path_holds_a_backslash(tmp_path):
    """The interpreter exists at a path with a backslash: the hook hands it the code and does not report it gone. The
    interpreter here is a stand-in sh script that reads the code and prints one line. Mutant: the path is rewritten
    with /, so the hook names another file and blocks the commit with the message that Headrace's Python is gone"""
    interpreter = tmp_path / "back\\slash" / "python"
    interpreter.parent.mkdir()
    interpreter.write_text("#!/bin/sh\ncat >/dev/null\necho stand-in interpreter ran >&2\n", encoding="utf-8")
    interpreter.chmod(0o755)
    hook = tmp_path / "pre-commit"
    hook.write_text(GitHooks.render_script(PRE_COMMIT_SCRIPT, str(interpreter)), encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k != "HEADRACE_HOOK_LENIENT"}
    result = subprocess.run(["sh", str(hook)], capture_output=True, text=True, cwd=tmp_path, env=env)
    assert (result.returncode, result.stderr) == (0, "stand-in interpreter ran\n")


# ---------- the interpreter is there ----------

@needs_sh
def test_the_wrapper_runs_the_check_with_its_interpreter(repo, monkeypatch):  # noqa: F811  (the fixture)
    _install_with_interpreter(repo, monkeypatch, sys.executable)
    (repo / "bad.py").write_text("def f(:\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    result = _commit(repo)
    assert result.returncode == 1, result.stdout + result.stderr
    assert "check did not pass" in result.stdout + result.stderr
    (repo / "bad.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    result = _commit(repo)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "check passed" in result.stdout + result.stderr   # git sends a hook's standard output to its stderr


@needs_sh
def test_modules_at_the_project_root_do_not_shadow_headrace(repo, monkeypatch):  # noqa: F811  (the fixture)
    """The hook's Python code comes from standard input, which puts the working directory (the repository root) first
    on sys.path. Mutant: the hook keeps that entry, and the project's own headrace package is imported"""
    (repo / "headrace").mkdir()
    (repo / "headrace" / "__init__.py").write_text("raise ImportError('the project root shadowed Headrace')\n",
                                                 encoding="utf-8")
    _install_with_interpreter(repo, monkeypatch, sys.executable)
    (repo / "ok.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "ok.py"], check=True)
    result = _commit(repo)
    assert "shadowed" not in result.stdout + result.stderr
    assert result.returncode == 0, result.stdout + result.stderr


# ---------- hooks of the earlier format are still this tool's ----------

@pytest.mark.parametrize("content", [V1_HOOK, V1_SH_HOOK], ids=["v1_shebang", "v1_sh"])
def test_status_uninstall_and_install_recognise_hooks_of_the_earlier_format(repo, content):  # noqa: F811  (the fixture)
    """Mutant: only the current marker line counts as this tool's"""
    hooks_dir = _hooks_dir(repo)
    for name in ("pre-commit", "post-commit"):
        (hooks_dir / name).write_text(content.replace("pre-commit", name), encoding="utf-8")
    hooks = GitHooks(str(repo))
    assert hooks.status()["installed"] == ["pre-commit", "post-commit"]
    result = hooks.install()
    assert result["success"] is True and result["backed_up"] == [], result
    assert not list(hooks_dir.glob("*" + BACKUP_SUFFIX))
    assert (hooks_dir / "pre-commit").read_text(encoding="utf-8").splitlines()[1] == HOOK_MARKER
    for name in ("pre-commit", "post-commit"):
        (hooks_dir / name).write_text(content.replace("pre-commit", name), encoding="utf-8")
    result = hooks.uninstall()
    assert sorted(result["removed"]) == ["post-commit", "pre-commit"] and result["restored"] == []
    assert not (hooks_dir / "pre-commit").exists() and not (hooks_dir / "post-commit").exists()


@pytest.mark.parametrize("content", [V2_HOOK, V2_HOOK.replace(" v2\n", " v3\n"), V2_HOOK.replace(" v2\n", " v10\n")],
                         ids=["v2_of_929d7c9f", "v3", "v10"])
def test_hooks_with_any_version_number_on_line_2_are_this_tools(repo, content):  # noqa: F811  (the fixture)
    """`# headrace managed hook v` with a version number on line 2 is this tool's, so the v2 hooks of an earlier
    development build and the hooks of a later format are listed, replaced without a backup and removed (review R6).
    Mutant: only the v1 marker line counts"""
    hooks_dir = _hooks_dir(repo)
    for name in ("pre-commit", "post-commit"):
        (hooks_dir / name).write_text(content, encoding="utf-8")
    hooks = GitHooks(str(repo))
    assert hooks.status()["installed"] == ["pre-commit", "post-commit"]
    result = hooks.install()
    assert result["success"] is True and result["backed_up"] == [], result
    assert (hooks_dir / "pre-commit").read_text(encoding="utf-8").splitlines()[1:3] == [V1_MARKER, FORMAT_LINE]
    for name in ("pre-commit", "post-commit"):
        (hooks_dir / name).write_text(content, encoding="utf-8")
    result = hooks.uninstall()
    assert sorted(result["removed"]) == ["post-commit", "pre-commit"] and result["restored"] == []


@pytest.mark.parametrize("marker", ["# headrace managed hook v", "# headrace managed hook vx", "# headrace managed hook v1.2",
                                    "# headrace managed hook v\u0661", "# headrace managed hook V1",
                                    "# headrace managed hook v 1"],
                         ids=["no_number", "letter", "dotted", "arabic_indic_digit", "capital_v", "space"])
def test_a_marker_line_without_a_plain_version_number_is_a_user_hook(repo, marker):  # noqa: F811  (the fixture)
    """Mutants: `v\\d*` (no number needed); `\\d` (any Unicode digit)"""
    hook = _hooks_dir(repo) / "pre-commit"
    hook.write_text(f"#!/bin/sh\n{marker}\nexit 0\n", encoding="utf-8")
    assert GitHooks(str(repo)).status()["installed"] == []


def test_a_v1_marker_with_extra_text_is_still_a_user_hook(repo):  # noqa: F811  (the fixture)
    hook = _hooks_dir(repo) / "pre-commit"
    hook.write_text(f"#!/bin/sh\n{V1_MARKER} (edited)\nexit 0\n", encoding="utf-8")
    assert GitHooks(str(repo)).status()["installed"] == []


# ---------- the documents ----------

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")


def _readme_section(heading):
    start = README.index(heading)
    end = README.find("\n## ", start + len(heading))
    return README[start:end]


def test_the_readme_describes_the_wrapper_with_its_marker_and_format_lines():
    """The GUIDE's Git hooks section names the sh wrapper, its marker and format lines, and what the post-commit hook
    does when its interpreter is gone (review R6). Mutant: the section quotes the format line without its
    `(sh wrapper)`"""
    section = _readme_section("\n## Git hooks\n")
    assert "`/bin/sh`" in section and f"`{HOOK_MARKER}`" in section and f"`{FORMAT_LINE}`" in section
    assert "`# headrace managed hook v` followed by a version number" in section
    assert "the post-commit hook only warns" in section


def test_the_readme_quotes_the_message_for_a_gone_interpreter_in_a_code_span():
    """Markdown reads `<interpreter>` outside code as an HTML tag, so in double quotes the placeholder vanished when
    rendered; in a code span it shows as written (review F22, as R13 did for the tree-sitter hint; review leftover 3).
    The quote is the hook's own message with the placeholder for the interpreter path. Mutant: the bullet keeps the
    double quotes (the text at ca72096f)"""
    section = _readme_section("\n## Git hooks\n")
    message = GONE_PRE[0].format(python="<interpreter>")
    assert f"starting with `{message}`, and names the ways to remove the hooks" in section
    assert "<interpreter>" not in re.sub(r"`[^`\n]*`", "", section)
    assert GONE_PRE[0].format(python="$headrace_python") in INTERPRETER_GONE["pre-commit"]


def test_the_changelog_records_the_wrapper():
    unreleased = _changelog.since("internal 0.1.1")
    assert f"`{HOOK_MARKER}`" in unreleased and "`HEADRACE_HOOK_LENIENT=1`" in unreleased
    assert f"`{FORMAT_LINE}`" in unreleased
