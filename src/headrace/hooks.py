"""
Git Hooks - Git hook integration

Provides the pre-commit and post-commit hook scripts, plus installing, uninstalling and showing the status of
the hooks.
What the hooks directory holds beside this tool's hooks, which `status` names, is told by hooks_others.
"""

import os
import re
import sys
import subprocess
from pathlib import Path
from typing import Optional

from . import children
from .git_runs import ANSWER_CUT_SHORT, git_answer, list_cap, no_git, no_repository, not_given, whole_name
from .git_state import passed_over, way_out
from .hooks_others import lines as _other_lines, others as _others
from .hooks_unreadable import HOOK_READ_BYTES, hook_head as _hook_head, noted as _noted, project_error, told_or_stopped, \
    unreadable as _unreadable
from .plain_symbols import PLAIN_ENV, plain_table, sh_mark
from .safe_io import path_is_dir
from .unsearchable import ABSENT, STANDS, repository_at, told_or_refused, untold_git
from .utils import error_reason, write_text_in_dir
from .visible import noun_for, verb_for, visible


# Second line (right after the shebang) of the hooks this tool installs. It stays v1 whatever the format, as earlier
# versions of Headrace look for exactly this line: they still list, replace and remove these hooks
HOOK_MARKER = "# headrace managed hook v1"
# A hook whose second line matches this, whatever its version number, counts as ours (the hooks an earlier development
# build wrote carry v2 there); user hooks that merely mention the tool name do not
HOOK_MARKER_LINE = re.compile(r"# headrace managed hook v[0-9]+")
# Third line of the hooks this tool installs: their format, a /bin/sh wrapper that checks that the interpreter it names
# still exists before handing it the hook's code (format 1, of Headrace 0.1.1, was a Python script whose shebang is the
# interpreter, or a /bin/sh hand-off when the interpreter path held whitespace, and has no format line; format 2 is
# the wrapper; format 3 is the wrapper whose post-commit hook follows HEADRACE_PLAIN). The current number, stated once
HOOK_FORMAT = 3
HOOK_FORMAT_LINE = f"# headrace hook format v{HOOK_FORMAT} (sh wrapper)"
_FORMAT_LINE = re.compile(r"# headrace hook format v([0-9]+)\b.*")
# When set to 1, failing to import this tool in the hook's interpreter (not installed, missing dependencies)
# only warns and lets the commit through; by default the commit is blocked
LENIENT_ENV = "HEADRACE_HOOK_LENIENT"
# Set by the sh wrapper for the hook's Python code: the hooks directory git ran the hook from (the directory part of
# $0), which the removal advice names
HOOKS_DIR_ENV = "HEADRACE_HOOKS_DIR"

# pre-commit hook script: the same implementation as `headrace pre-commit --staged`; it checks the content about
# to be committed from the staging area and blocks the commit when a file's go_ahead is False (an error-level
# violation, or a risk score that reaches the threshold)
PRE_COMMIT_SCRIPT = '''#!/usr/bin/env python
# headrace managed hook v1
"""
headrace pre-commit hook

Before a commit, checks the staged content about to be committed and blocks the commit when a file's go_ahead is
False (same as headrace pre-commit --staged).
When the hook's interpreter cannot import headrace (not installed, missing dependencies), the commit is blocked; with
HEADRACE_HOOK_LENIENT=1 set, the hook only warns and lets the commit through.
Install: headrace hooks install
Uninstall: headrace hooks uninstall
"""

import os
import sys

def main():
    """Main: check the staged content about to be committed"""
    try:
        from headrace.cli_commands import run_pre_commit
    except ImportError as e:
        print(f"headrace pre-commit: cannot import the checker ({type(e).__name__}: {e}), no check was run", file=sys.stderr)
        print(f"  interpreter used by the hook: {sys.executable}", file=sys.stderr)
        hooks_dir = os.environ.get("HEADRACE_HOOKS_DIR") or ".git/hooks"
        print(f"  to remove the hooks: reinstall Headrace and run headrace hooks uninstall, or delete {hooks_dir}/pre-commit "
              f"and {hooks_dir}/post-commit and restore any <hook>.headrace-backup", file=sys.stderr)
        if os.environ.get("HEADRACE_HOOK_LENIENT") == "1":
            print("  HEADRACE_HOOK_LENIENT=1: skipping the check and letting this commit through", file=sys.stderr)
            return 0
        print("  commit blocked: install headrace and its dependencies in this interpreter and try again, "
              "or set HEADRACE_HOOK_LENIENT=1 to skip the check", file=sys.stderr)
        return 1
    try:
        return run_pre_commit(staged=True)
    except Exception as e:  # the check itself failed: print a single line with the reason and block the commit
        print(f"headrace pre-commit: the check raised an error ({type(e).__name__}: {e}); commit blocked", file=sys.stderr)
        return 1

def replace_unencodable():
    """Standard output and error never fail on a character their encoding cannot show (it is replaced), as in the
    headrace command; outside Windows the stream's own encoding is kept, on Windows it is UTF-8"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if sys.platform == "win32":
                stream.reconfigure(encoding="utf-8", errors="replace")
            else:
                stream.reconfigure(errors="replace")
        except Exception:
            pass

if __name__ == "__main__":
    # The sh wrapper hands this code to Python on standard input, which puts the working directory (the repository
    # root) first on sys.path; drop it, so the project's own modules cannot shadow headrace or its dependencies
    if sys.path[:1] == [""]:
        del sys.path[0]
    replace_unencodable()
    sys.exit(main())
'''

# post-commit hook script
POST_COMMIT_SCRIPT = '''#!/usr/bin/env python
# headrace managed hook v1
"""
headrace post-commit hook

After a commit, exports graph.json (.headrace/graph.json) automatically. The commit is already done, so an export
failure only shows a notice.
Install: headrace hooks install
Uninstall: headrace hooks uninstall
"""

import os
import sys

# The plain forms of the symbols, from Headrace's table (headrace.cli_plain), written in when the hook was installed
PLAIN = @PLAIN_TABLE@

def plain(text):
    """text with each symbol replaced by its plain form when HEADRACE_PLAIN is 1 (as the headrace command reads it)"""
    if os.environ.get("HEADRACE_PLAIN") == "1":
        for symbol, form in PLAIN:
            text = text.replace(symbol, form)
    return text

def main():
    """Main: export the current scan result after every commit (the commit is already done; an export failure only
    shows a notice and does not affect the commit)"""
    try:
        from headrace import Headrace
        from headrace.sync import DataSync
    except ImportError as e:
        print(plain(f"⚠️ headrace post-commit: cannot import ({type(e).__name__}: {e}), graph.json was not exported"), file=sys.stderr)
        hooks_dir = os.environ.get("HEADRACE_HOOKS_DIR") or ".git/hooks"
        print(f"  to remove the hooks: reinstall Headrace and run headrace hooks uninstall, or delete {hooks_dir}/pre-commit "
              f"and {hooks_dir}/post-commit and restore any <hook>.headrace-backup", file=sys.stderr)
        return 0
    
    try:
        guard = Headrace(".")
        result = DataSync(".").export_graph_json(guard.scan_project())
    except Exception as e:
        print(plain(f"⚠️ failed to export graph.json: {e}"))
        return 0
    
    if result.success:
        nodes, edges = result.nodes_synced, result.edges_synced
        print(plain(f"✅ exported graph.json: {nodes} node{'' if nodes == 1 else 's'}, {edges} edge{'' if edges == 1 else 's'}"))
    else:
        print(plain(f"⚠️ {result.message}"))
    return 0

def replace_unencodable():
    """Standard output and error never fail on a character their encoding cannot show (it is replaced), as in the
    headrace command; outside Windows the stream's own encoding is kept, on Windows it is UTF-8"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if sys.platform == "win32":
                stream.reconfigure(encoding="utf-8", errors="replace")
            else:
                stream.reconfigure(errors="replace")
        except Exception:
            pass

if __name__ == "__main__":
    # The sh wrapper hands this code to Python on standard input, which puts the working directory (the repository
    # root) first on sys.path; drop it, so the project's own modules cannot shadow headrace or its dependencies
    if sys.path[:1] == [""]:
        del sys.path[0]
    replace_unencodable()
    sys.exit(main())
'''.replace("@PLAIN_TABLE@", plain_table())


# What the sh wrapper of each hook does when the interpreter it names is gone (Headrace was uninstalled with pipx or uv
# tool, or its Python was removed): a Headrace message on standard error with the ways to remove the hooks; the
# pre-commit hook then blocks the commit unless HEADRACE_HOOK_LENIENT=1 is set, and the post-commit hook, which cannot
# block a commit, only warns. The ways to remove the hooks name the hooks directory (hooks_dir), which the wrapper
# reads from $0: core.hooksPath and linked worktrees put the hooks elsewhere than .git/hooks
HOOKS_REMOVAL = ("  to remove the hooks: reinstall Headrace and run headrace hooks uninstall, or delete "
                 "{hooks_dir}/pre-commit and {hooks_dir}/post-commit and restore any <hook>.headrace-backup")
_SH_HOOKS_REMOVAL = HOOKS_REMOVAL.format(hooks_dir="$headrace_hooks_dir")
INTERPRETER_GONE = {
    "pre-commit": (
        'if [ ! -f "$headrace_python" ]; then\n'
        '    printf \'%s\\n\' "headrace pre-commit: Headrace\'s Python is gone ($headrace_python), so Headrace was probably '
        'uninstalled; no check was run" >&2\n'
        f'    printf \'%s\\n\' "{_SH_HOOKS_REMOVAL}" >&2\n'
        '    if [ "$HEADRACE_HOOK_LENIENT" = "1" ]; then\n'
        '        printf \'%s\\n\' "  HEADRACE_HOOK_LENIENT=1: skipping the check and letting this commit through" >&2\n'
        '        exit 0\n'
        '    fi\n'
        '    printf \'%s\\n\' "  commit blocked: reinstall Headrace, or set HEADRACE_HOOK_LENIENT=1 to skip the '
        'check" >&2\n'
        '    exit 1\n'
        'fi\n'),
    "post-commit": (
        'if [ ! -f "$headrace_python" ]; then\n'
        + "".join(f"    {line}\n" for line in sh_mark("\u26a0\ufe0f").splitlines()) +
        '    printf \'%s\\n\' "$headrace_mark headrace post-commit: Headrace\'s Python is gone ($headrace_python), so Headrace was '
        'probably uninstalled; graph.json was not exported" >&2\n'
        f'    printf \'%s\\n\' "{_SH_HOOKS_REMOVAL}" >&2\n'
        '    exit 0\n'
        'fi\n'),
}

BACKUP_SUFFIX = ".headrace-backup"
MAX_HOOK_BYTES = HOOK_READ_BYTES
NOT_A_REPO = "not in a Git repository, cannot manage hooks"
# Where git is there and does not answer one of the questions of the hooks commands: nothing is done
CANNOT_MANAGE = "cannot manage hooks: {reason}"
# Where git says "not a git repository" and one is not absent: the way out of git_state, and what to do again
AND_AGAIN = "{reason}; {way}, then run the command again"


def _names(hooks: list) -> str:
    """List of hook names, joined with a comma and a space"""
    return ", ".join(hooks)


# The third line of a hook of format 1 (Headrace 0.1.1), which has no format line: the start of the Python script's
# docstring, or the hand-off of its /bin/sh form
_FORMAT_1_THIRD = re.compile(r'"""|exec ".*" - "\$@" <<\'HEADRACE_HOOK\'')


def hook_format(path: Path) -> Optional[int]:
    """The format of a hook of this tool: the number of its third line, the format line; 1 for a hook of format 1
    (no format line, its third line that format's); None for a third line this Headrace does not know (a hook edited by
    hand). The one rule `hooks status` reads"""
    data = _hook_head(path)
    if data is None:
        return HOOK_FORMAT
    lines = data.decode("utf-8", errors="replace").split("\n", 3)
    third = lines[2].rstrip("\r").strip() if len(lines) >= 3 else ""
    found = _FORMAT_LINE.fullmatch(third)
    if found:
        return int(found.group(1))
    return 1 if _FORMAT_1_THIRD.fullmatch(third) else None


def _renew(names) -> str:
    return f"run headrace hooks install to renew {noun_for(len(names), 'it', 'them')}"


def _still_works(older: dict) -> str:
    """What an older hook still does (the designer's Q5): it works; the post-commit hook of an older format prints its
    symbols whatever HEADRACE_PLAIN says, while the pre-commit hook of every format hands its output to run_pre_commit,
    which follows the variable"""
    works = f"{noun_for(len(older), 'it', 'they')} {verb_for(len(older), 'still works')}"
    if "post-commit" not in older:
        return works
    return works + (" but does not follow" if len(older) == 1 else ", but the post-commit hook does not follow") + \
        f" {PLAIN_ENV}"


def _format_notes(formats: dict) -> list:
    """The lines of `hooks status` on the installed hooks of an older format (an info: they still work) and on those
    of a format this Headrace does not know (None), each with how to renew them"""
    older = {name: number for name, number in formats.items() if number is not None}
    unknown = [name for name, number in formats.items() if number is None]
    lines = []
    if older:
        listed = ", ".join(f"{name} (hook format v{number})" for name, number in older.items())
        lines.append(f"ℹ️ older format: {listed[:-1]}; this Headrace writes v{HOOK_FORMAT}): "
                     f"{_still_works(older)}; {_renew(older)}")
    if unknown:
        listed = ", ".join(f"{name} (a format this Headrace does not know)" for name in unknown)
        lines.append(f"unknown format: {listed}: {_renew(unknown)}")
    return lines


class GitHooks:
    """Git hook management: installs into the hooks directory git actually uses (core.hooksPath and worktrees
    are supported); existing hooks that are not ours are backed up first and restored on uninstall. git is asked where its
    directory is and where its hooks directory is; where it is there and does not answer, no operation reads, writes, moves
    or removes a hook, and each says why (git_failure; a new object asks again); so it is where a .git stands that git cannot
    use (_unusable). seconds: the limit of
    time of each question (the command line's reading of HEADRACE_GIT_TIMEOUT; its row in children.LIMITS where none is given)"""

    def __init__(self, project_path: str = ".", seconds: Optional[float] = None):
        # When the path is no directory whose contents can be told, do not search upward for an enclosing repository;
        # every operation fails (hooks_unreadable.project_error)
        self.path_error: Optional[str] = project_error(project_path)
        self._seconds = children.default("git time") if seconds is None else seconds
        self.git_failure: Optional[str] = None  # why git did not answer a question, the first of them
        self._typed_whole = os.path.isabs(project_path)  # the path was given as an absolute one
        self._unusable: Optional[str] = None  # a .git that stands and that git cannot use, and the way out
        self.project_path = Path(os.path.abspath(project_path)) if self.path_error else Path(project_path).resolve()
        self._hooks_dir: Optional[Path] = None
        self.git_dir = None if self.path_error else self._find_git_dir()

    def _ask(self, *args: str) -> bytes:
        """git's whole answer to a question asked in the path given"""
        return git_answer(list(args), self.project_path, seconds=self._seconds, cap=list_cap())

    def _git(self, what: str, *args: str) -> Optional[str]:
        """git's answer of one name, its blanks and line breaks kept (they may stand in a directory's name); None where there
        is no git program or no repository, and where git does not answer, which git_failure then says. "Not a git repository"
        means that there is none only where unsearchable.repository_at confirms it: a .git that stands is _unusable. what:
        what is asked for, in the words of an answer that is not whole"""
        try:
            name = whole_name(self._ask(*args))
            if name is not None:
                return name
            reason = ANSWER_CUT_SHORT.format(what=what)
        except (OSError, subprocess.CalledProcessError) as error:
            if no_git(error):
                return None
            reason = not_given(error)
            if isinstance(error, subprocess.CalledProcessError) and no_repository(error):
                repository = repository_at(self.project_path)
                if repository.answer == ABSENT:
                    return None
                reason = AND_AGAIN.format(reason=reason, way=way_out(repository, self._shown_place))
                if repository.answer == STANDS:
                    self._unusable = reason
                    return None
        self.git_failure = self.git_failure or reason
        return None

    def _find_git_dir(self) -> Optional[Path]:
        """Find the git directory: ask git first; where it gives none, search upward for a .git directory (after a failure
        of git what is found is not used: _unavailable). A .git of the project that cannot be told speaks first; one above it
        that cannot be looked up is said with git's line where git gave one, else as the project's own"""
        out = self._git("the git directory", "rev-parse", "--absolute-git-dir")
        if out:
            self._look_nearer(Path(out))
            return Path(out)
        untold_git(self.project_path)  # the project's own .git that cannot be told: git's readers' sentence (IT-2)
        for current in (self.project_path, *self.project_path.parents):
            git_dir = current / ".git"
            try:
                if path_is_dir(git_dir):
                    return git_dir
            except OSError:  # one above the project that cannot be looked up
                if self.git_failure is not None:
                    return None  # git's own line says why
                told_or_refused(git_dir, self.project_path)
        return None

    def _shown_place(self, place: str) -> str:
        """The place of a .git, given from project_path, as it is true where the command was typed: counted from the current
        directory, or the absolute path where the path was given as one (or no relative one exists: another drive)"""
        whole = os.path.normpath(self.project_path / place)  # project_path is a real place: no link is folded away
        if not self._typed_whole:
            try:
                return visible(Path(os.path.relpath(whole, os.path.realpath(os.curdir))).as_posix())
            except (OSError, ValueError):
                pass
        return visible(whole)

    def _look_nearer(self, used: Path) -> None:
        """git answered, for the repository at used: a nearer .git that it cannot use and passed over is _unusable, as in
        safe_write. Not asked with GIT_DIR: git was told where to look and passed over nothing, and the hooks go where it
        looks (safe_write asks there too, since it protects against a .git that may come into use)"""
        if "GIT_DIR" in os.environ:
            return
        try:
            nearer = passed_over(self.project_path, used, self._ask, self._shown_place)
        except (OSError, subprocess.CalledProcessError) as error:
            self.git_failure = not_given(error)
        else:
            if nearer is not None:
                self._unusable = AND_AGAIN.format(reason=nearer.reason, way=nearer.way)

    def is_git_repo(self) -> bool:
        """Whether we are inside a Git repository"""
        return self.git_dir is not None

    def _unavailable(self) -> Optional[dict]:
        """Failure result when the hooks cannot be managed (invalid path, git does not answer, a .git it cannot use, not a Git
        repository); None when they can. Every question is asked before anything is read or done. Hooks that cannot be told
        stop the command (hooks_dir) before the word on a .git that git cannot use: what would mend that is not known"""
        if self.path_error is not None:
            return {"success": False, "message": self.path_error}
        if self.git_failure is None and self.is_git_repo():
            self._hooks_dir = self._find_hooks_dir()
        if self.git_failure is not None:
            return {"success": False, "message": CANNOT_MANAGE.format(reason=self.git_failure)}
        if self._unusable is not None:
            if self._hooks_dir is not None:
                self.hooks_dir()
            return {"success": False, "message": CANNOT_MANAGE.format(reason=self._unusable)}
        if not self.is_git_repo():
            return {"success": False, "message": NOT_A_REPO}
        return None

    def _find_hooks_dir(self) -> Path:
        """The hooks directory git actually uses (honors core.hooksPath); that of git_dir where git gives none"""
        out = self._git("the hooks directory", "rev-parse", "--git-path", "hooks")
        return self.project_path / out if out else self.git_dir / "hooks"

    def hooks_dir(self) -> Path:
        """The hooks directory of an operation, as _unavailable found it before (asked for here where none did); stops where
        its hooks cannot be told (IT-1, IT-2)"""
        if self._hooks_dir is None:
            self._hooks_dir = self._find_hooks_dir()
        told_or_stopped(self._hooks_dir, ("pre-commit", "post-commit"), self.project_path)
        return self._hooks_dir

    @staticmethod
    def render_script(script: str, interpreter: Optional[str] = None, hook_name: Optional[str] = None) -> str:
        """The hook file for a hook template: a /bin/sh wrapper whose second line is this tool's marker line and whose
        third line is its format line. It names the interpreter (the current one by default; on Windows with its
        backslashes written as /) in one single-quoted assignment and hands the template's Python code to it on
        standard input; when that interpreter is gone, it prints the message of the hook (hook_name; the post-commit
        one for POST_COMMIT_SCRIPT, otherwise the pre-commit one) on standard error instead"""
        interpreter = interpreter or sys.executable
        if sys.platform == "win32":   # Git for Windows' sh; elsewhere a backslash is a character of the file name
            interpreter = interpreter.replace("\\", "/")
        body = script.split("\n", 1)[1] if script.startswith("#!") else script
        if not body.startswith(HOOK_MARKER + "\n"):
            body = f"{HOOK_MARKER}\n{body}"
        hook_name = hook_name or ("post-commit" if script == POST_COMMIT_SCRIPT else "pre-commit")
        quoted = "'" + interpreter.replace("'", "'\\''") + "'"
        return (f"#!/bin/sh\n{HOOK_MARKER}\n{HOOK_FORMAT_LINE}\n"
                "# Runs the Python code below with the interpreter of the Headrace installation that installed it\n"
                f"headrace_python={quoted}\n"
                "case $0 in */*) headrace_hooks_dir=${0%/*} ;; *) headrace_hooks_dir=. ;; esac\n"
                f"{INTERPRETER_GONE[hook_name]}"
                f'export {HOOKS_DIR_ENV}="$headrace_hooks_dir"\n'
                f"exec \"$headrace_python\" - \"$@\" <<'HEADRACE_HOOK'\n{body}\nHEADRACE_HOOK\n")

    @staticmethod
    def _is_ours(path: Path) -> bool:
        """Whether this is a hook installed by this tool: a regular file (symlinks not followed) whose second
        line alone, after stripping \\r and surrounding whitespace, is a marker line, `# headrace managed hook v` and a
        version number (HOOK_MARKER_LINE). A file with the marker on another line (the first or the third), a hook
        installed under an old name, and a user hook that mentions the tool name or the template text do not count;
        they are backed up and restored as ordinary user hooks."""
        data = _hook_head(path)
        if data is None:
            return False
        text = data.decode("utf-8", errors="replace")  # invalid bytes must not silently vanish
        lines = text.split("\n", 2)
        return len(lines) >= 2 and HOOK_MARKER_LINE.fullmatch(lines[1].rstrip("\r").strip()) is not None

    def install(self, hooks: list = None) -> dict:
        """Install the Git hooks; any other existing hook is backed up as <name>.headrace-backup.
        All hooks to install are checked first: if any of their locations holds a hook that is not ours and a
        backup file already exists, fail before touching any file, leaving the hooks directory as it was."""
        failure = self._unavailable()
        if failure is not None:
            return failure

        hooks = hooks or ["pre-commit", "post-commit"]
        hooks_dir = self.hooks_dir()
        scripts = {"pre-commit": PRE_COMMIT_SCRIPT, "post-commit": POST_COMMIT_SCRIPT}
        hooks = [hook_name for hook_name in hooks if hook_name in scripts]
        unreadable = _unreadable(hooks_dir, hooks)  # handled as hooks of another tool; every answer says so (AZL-48)

        # Check phase: lexists, so a dangling symlink also counts as an existing hook
        for hook_name in hooks:
            hook_path = hooks_dir / hook_name
            backup_path = hooks_dir / (hook_name + BACKUP_SUFFIX)
            if os.path.lexists(hook_path) and not self._is_ours(hook_path) and os.path.lexists(backup_path):
                return _noted({"success": False, "installed": [], "backed_up": [],
                               "message": f"{hook_name} already has a backup {backup_path.name}; to avoid overwriting "
                                          "a user hook, no hooks were installed and the hooks directory was left "
                                          "unchanged"}, unreadable, [])

        installed, backed_up = [], []
        try:
            hooks_dir.mkdir(parents=True, exist_ok=True)
            for hook_name in hooks:
                hook_path = hooks_dir / hook_name
                backup_path = hooks_dir / (hook_name + BACKUP_SUFFIX)
                # Back up any other existing hook (a dangling link is backed up as the link itself; it is not
                # followed to write somewhere else)
                if os.path.lexists(hook_path) and not self._is_ours(hook_path):
                    os.replace(hook_path, backup_path)
                    backed_up.append(hook_name)
                # Temporary file in the same directory + atomic replace: when the target is a symlink, the link
                # itself is replaced
                write_text_in_dir(hooks_dir, hook_name, self.render_script(scripts[hook_name], hook_name=hook_name))
                if sys.platform != "win32":
                    os.chmod(hook_path, 0o755)
                installed.append(hook_name)
        except OSError as e:
            return _noted({"success": False, "installed": installed, "backed_up": backed_up,
                           "message": f"cannot write the hooks directory: {error_reason(e)}"}, unreadable, backed_up)

        parts = [f"installed hooks: {_names(installed)}"] if installed else ["no hooks to install"]
        if backed_up:
            parts.append(f"backed up existing hooks: {_names(backed_up)} (restored on uninstall)")
        return _noted({"success": True, "message": "; ".join(parts), "installed": installed, "backed_up": backed_up,
                       "hooks_dir": str(hooks_dir)}, unreadable, backed_up)

    def uninstall(self, hooks: list = None) -> dict:
        """Uninstall this tool's hooks (other hooks are left alone) and restore the original hooks backed up at
        install time."""
        failure = self._unavailable()
        if failure is not None:
            return failure

        hooks = hooks or ["pre-commit", "post-commit"]
        hooks_dir = self.hooks_dir()
        removed, restored = [], []
        # A hook file that cannot be read is not known to be Headrace's: it stays, and the answer says so (AZL-48)
        unreadable = _unreadable(hooks_dir, hooks)
        try:
            for hook_name in hooks:
                hook_path = hooks_dir / hook_name
                backup_path = hooks_dir / (hook_name + BACKUP_SUFFIX)
                if self._is_ours(hook_path):
                    hook_path.unlink()
                    removed.append(hook_name)
                if os.path.lexists(backup_path) and not os.path.lexists(hook_path):
                    os.replace(backup_path, hook_path)
                    restored.append(hook_name)
        except OSError as e:
            return _noted({"success": False, "removed": removed, "restored": restored,
                           "message": f"cannot modify the hooks directory: {error_reason(e)}"}, unreadable, [])

        parts = [f"uninstalled hooks: {_names(removed)}"] if removed else []
        if restored:
            parts.append(f"restored existing hooks: {_names(restored)}")
        message = "; ".join(parts) or "no hooks to uninstall"
        return _noted({"success": True, "message": message, "removed": removed, "restored": restored}, unreadable, [])

    def status(self) -> dict:
        """Show which hooks this tool has installed"""
        failure = self._unavailable()
        if failure is not None:
            return failure

        hooks_dir = self.hooks_dir()
        installed_hooks = [name for name in ("pre-commit", "post-commit") if self._is_ours(hooks_dir / name)]
        result = {
            "success": True,
            "installed": installed_hooks,
            "message": f"installed hooks: {_names(installed_hooks)}" if installed_hooks else "no hooks of this tool are installed",
        }
        # The installed hooks of an older format: said, with how to renew them (they are not renewed by themselves)
        older = {name: hook_format(hooks_dir / name) for name in installed_hooks}
        older = {name: number for name, number in older.items() if number is None or number < HOOK_FORMAT}
        if older:
            result["older"] = list(older)
            result["message"] += "".join("\n" + line for line in _format_notes(older))
        # A hook file that cannot be read, Headrace's or not: a line of its own; a hooks directory that cannot be
        # searched, once in their place (AZL-48)
        unreadable = _unreadable(hooks_dir, ("pre-commit", "post-commit"))
        if unreadable:
            result["unreadable"] = list(unreadable)
        _noted(result, unreadable, sep="\n")
        # What else the hooks directory holds, one line each after those (the designer's answer 11 of 2026-12-10)
        others = _others(hooks_dir, self.project_path, self._is_ours, unreadable)
        result.update(others)
        result["message"] += "".join("\n" + line for line in _other_lines(others))
        return result
