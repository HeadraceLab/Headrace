"""A trial project with nested Git checkouts for the tests of ruling W30 (2026-11-15, narrowed after the review of
wave 2): the outer repository ignores ignored/ and .claude/worktrees/; it holds three linked worktrees of its own
repository, the checkouts that are roots (KINDS: under an ignored directory, .claude/worktrees/wt; under a directory
that is not ignored, wtplain; under a hidden directory that is not ignored, .work/wt), a linked worktree whose rules
file is removed (wtnorules: the built-in rules), and two nested repositories that are no roots (vendor/lib, norules).
Each checkout with rules has its own (max_file_lines 30; the outer project's is 20), and BAD breaks a layer rule, the
size limit and a forbidden pattern of each. Everything is built under the directory given (pytest's temporary
directories)."""
import json
import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent / "src"
BAD = ("from src.repositories.store import get\n\n\ndef show(text):\n    return eval(text) or get()\n"
       + "".join(f"X{i} = {i}\n" for i in range(30)))
GOOD = "def shown():\n    return 1\n"
KINDS = {"wt_ignored": ".claude/worktrees/wt", "wt_plain": "wtplain", "wt_hidden": ".work/wt"}
NO_RULES = "wtnorules"
NESTED_REPOS = ("vendor/lib", "norules")
VIEW = "src/views/bad.py"
TARGET = "src.repositories.store"


def rules(lines: int) -> str:
    return ('layers:\n  - name: views\n    pattern: "src/views/**"\n    forbidden_dependencies: [repositories]\n'
            '  - name: repositories\n    pattern: "src/repositories/**"\n    forbidden_dependencies: []\n'
            f'size:\n  max_file_lines: {lines}\nforbidden_patterns:\n  dangerous_calls: true\n')


def git_env() -> dict:
    # The tool's own variables are cleared by conftest (HEADRACE_KEY_DIR, the session's key directory, is kept)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k != "HEADRACE_PROJECT"}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return env


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True, env=git_env())


def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


_PACKAGE = {"src/__init__.py": "", "src/views/__init__.py": "", "src/repositories/__init__.py": "",
            "src/repositories/store.py": "def get():\n    return 1\n"}


def build(base: Path) -> Path:
    """The outer project under base, with the nested checkouts; returns its real path"""
    outer = base / "outer"
    _write(outer, {".gitignore": "ignored/\n.claude/worktrees/\n", ".headrace/rules.yaml": rules(20), **_PACKAGE,
                   "src/views/ok.py": GOOD})
    git(outer, "init", "-q")
    git(outer, "add", "-A")
    git(outer, "commit", "-qm", "outer")
    for path in (*KINDS.values(), NO_RULES):
        git(outer, "worktree", "add", "-q", "--detach", path)
    for kind in KINDS:
        _write(outer / KINDS[kind], {".headrace/rules.yaml": rules(30)})
    (outer / NO_RULES / ".headrace/rules.yaml").unlink()
    for repo in NESTED_REPOS:
        _write(outer / repo, {".headrace/rules.yaml": rules(30), **_PACKAGE})
        git(outer / repo, "init", "-q")
    _write(outer, {"ignored/src/views/bad.py": BAD, "src/views/bad_ctrl.py": BAD})
    for nested in (*KINDS.values(), NO_RULES, *NESTED_REPOS):
        _write(outer / nested, {VIEW: BAD})
    return outer.resolve()


def cli_json(cwd: Path, path: str) -> dict:
    """What `headrace check <path> -f json` prints, run in cwd with this tree's code"""
    env = {**git_env(), "PYTHONPATH": str(SRC)}
    done = subprocess.run([sys.executable, "-c", "import sys; from headrace.cli import main; sys.exit(main())",
                           "check", path, "-f", "json"], cwd=str(cwd), env=env, capture_output=True, text=True)
    return json.loads(done.stdout)


def findings(payload: dict) -> list:
    """The findings of a check result, comparable across tools: (type, severity, message, line)"""
    return sorted((v["type"], v["severity"], v["message"], v["line"]) for v in payload.get("violations") or [])
