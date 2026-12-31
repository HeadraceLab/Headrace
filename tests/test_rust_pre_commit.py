"""The pre-commit hook for Rust: `headrace pre-commit --staged` checks the staged .rs files of a Rust repository (naming
and the layer rules through use crate:: paths), leaves Cargo.toml alone, and fails on a staged layer violation."""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

RULES = """layers:
  - name: views
    pattern: "src/views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/services/**"
test_presence:
  enabled: false
"""

FILES = {
    "Cargo.toml": '[package]\nname = "app"\n\n[[bin]]\nname = "Bad_Script"\npath = "src/main.rs"\n',
    ".headrace/rules.yaml": RULES,
    "src/lib.rs": "pub mod views;\npub mod services;\npub fn Bad_Name() {}\npub struct bad_type;\n",
    "src/main.rs": "fn main() {}\n",
    "src/views/mod.rs": "pub fn render() {}\n",
    "src/services/mod.rs": "pub struct S;\n",
}


@pytest.fixture
def git_env(tmp_path, monkeypatch):
    empty = tmp_path / "empty.gitconfig"
    empty.write_text("", encoding="utf-8")
    for key, value in {"GIT_CONFIG_GLOBAL": str(empty), "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def _git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)


def test_pre_commit_checks_staged_rust_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _write(tmp_path / "repo", FILES)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "src/lib.rs" in out and "function name 'Bad_Name'" in out and "class name 'bad_type'" in out
    assert "Cargo.toml" not in out and "Bad_Script" not in out
    # A staged file of the views layer that uses the services layer through a crate:: path fails the hook
    _write(repo, {"src/views/page.rs": "use crate::services::S;\n\npub fn page(_: S) {}\n",
                  "src/views/mod.rs": "pub mod page;\npub fn render() {}\n"})
    _git(repo, "add", "-A")
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1, out.out + out.err
    assert "src/views/page.rs" in out.out + out.err
    assert "dependency from the 'views' layer on the 'services' layer is forbidden (crate::services::S)" in \
        out.out + out.err
