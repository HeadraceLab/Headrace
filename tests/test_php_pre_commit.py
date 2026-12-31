"""The pre-commit hook for PHP: `headrace pre-commit --staged` checks the staged .php files of a PHP repository (naming
and the layer rules through use App\\... paths resolved by the Composer autoload table), judges the staged content
rather than the working tree, leaves composer.json and the .phtml and .inc files alone, and fails on a staged layer
violation."""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

RULES = """layers:
  - name: views
    pattern: "src/Views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "src/Services/**"
test_presence:
  enabled: false
"""

FILES = {
    "composer.json": '{"name": "acme/Bad_Package", "autoload": {"psr-4": {"App\\\\": "src/"}}}\n',
    ".headrace/rules.yaml": RULES,
    "src/Models/Widget.php": "<?php\nnamespace App\\Models;\n\nclass bad_type\n{\n    public function Bad_Name() {}\n}\n",
    "src/Services/Mailer.php": "<?php\nnamespace App\\Services;\n\nclass Mailer {}\n",
    "src/Views/Home.php": "<?php\nnamespace App\\Views;\n\nclass Home {}\n",
    "templates/page.phtml": "<?php class bad_template {} ?>\n",
    "lib/legacy.inc": "<?php class bad_include {}\n",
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


def test_pre_commit_checks_staged_php_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _write(tmp_path / "repo", FILES)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    # The working tree differs from the index: the staged content is judged
    _write(repo, {"src/Models/Widget.php": "<?php\nnamespace App\\Models;\n\nclass Widget {}\n"})
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "src/Models/Widget.php" in out
    assert "class name 'bad_type'" in out and "function name 'Bad_Name'" in out
    assert "composer.json" not in out and "Bad_Package" not in out
    assert "bad_template" not in out and "bad_include" not in out
    # A staged file of the views layer that uses the services layer through a use App\... path fails the hook
    _write(repo, {"src/Views/Page.php": "<?php\nnamespace App\\Views;\n\nuse App\\Services\\Mailer;\n\n"
                                        "class Page\n{\n    public function send(Mailer $m) {}\n}\n"})
    _git(repo, "add", "src/Views/Page.php")
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1, out.out + out.err
    assert "src/Views/Page.php" in out.out + out.err
    assert "dependency from the 'views' layer on the 'services' layer is forbidden (App\\Services\\Mailer)" in \
        out.out + out.err
