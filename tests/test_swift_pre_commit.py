"""The pre-commit hook for Swift: `headrace pre-commit --staged` checks the staged .swift files of a Swift repository
(naming after the Swift API Design Guidelines, and the layer rules through imports resolved by the module model),
judges the staged content rather than the working tree, checks the package manifests Package.swift and
Package@swift-*.swift only for their note (no violation), and fails on a staged layer violation."""
import subprocess
import sys
from pathlib import Path

import pytest

from headrace import cli

RULES = """layers:
  - name: views
    pattern: "Sources/Views/**"
    forbidden_dependencies: [services]
  - name: services
    pattern: "Sources/Services/**"
test_presence:
  enabled: false
"""

MANIFEST = ('// swift-tools-version:5.9\nimport PackageDescription\n\nfunc bad_helper() -> String { "x" }\n\n'
            'let package = Package(\n    name: "App",\n    targets: [\n        .target(name: "Models"),\n'
            '        .target(name: "Services"),\n        .target(name: "Views", dependencies: ["Services"]),\n'
            '    ]\n)\n')

FILES = {
    "Package.swift": MANIFEST,
    "Package@swift-5.9.swift": "import PackageDescription\nlet bad_variant = 1\n",
    ".headrace/rules.yaml": RULES,
    "Sources/Models/Widget.swift": "public class bad_type {\n    public func bad_name() { }\n}\n",
    "Sources/Services/Mailer.swift": "public struct Mailer {\n    public init() { }\n    public func send() { }\n}\n",
    "Sources/Views/Home.swift": "public struct Home { }\n",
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


def _staged_repo(tmp_path, monkeypatch):
    repo = _write(tmp_path / "repo", FILES)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    monkeypatch.chdir(repo)
    monkeypatch.setattr(sys, "argv", ["headrace", "pre-commit", "--staged"])
    return repo


def test_pre_commit_checks_staged_swift_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _staged_repo(tmp_path, monkeypatch)
    # The working tree differs from the index: the staged content is judged
    _write(repo, {"Sources/Models/Widget.swift": "public class Widget { }\n"})
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "Sources/Models/Widget.swift" in out
    assert "class name 'bad_type'" in out and "function name 'bad_name'" in out
    assert "bad_helper" not in out and "bad_variant" not in out


def test_pre_commit_gives_the_staged_manifests_their_note(tmp_path, git_env, monkeypatch, capsys):
    """A-6: the staged manifests are checked like check_file checks them: the manifest note, no violation"""
    from headrace import cli_commands
    from headrace.core import SWIFT_MANIFEST_NOTE
    checked = {}
    original = cli_commands.check_staged_content

    def spy(guard, file_path, data):
        result = original(guard, file_path, data)
        checked[file_path] = result
        return result
    monkeypatch.setattr(cli_commands, "check_staged_content", spy)
    _staged_repo(tmp_path, monkeypatch)
    assert cli.main() == 0
    for rel in ("Package.swift", "Package@swift-5.9.swift"):
        assert checked[rel].violations == [] and checked[rel].skipped_checks == [SWIFT_MANIFEST_NOTE]
    assert "bad_helper" not in capsys.readouterr().out


def test_pre_commit_fails_on_a_staged_layer_violation(tmp_path, git_env, monkeypatch, capsys):
    """A staged file of the views layer that imports the services module and uses its type fails the hook"""
    repo = _staged_repo(tmp_path, monkeypatch)
    _write(repo, {"Sources/Views/Page.swift": "import Services\n\npublic struct Page {\n"
                                             "    public func send(_ m: Mailer) { m.send() }\n}\n"})
    _git(repo, "add", "Sources/Views/Page.swift")
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1, out.out + out.err
    assert "Sources/Views/Page.swift" in out.out + out.err
    assert "dependency from the 'views' layer on the 'services' layer is forbidden" in out.out + out.err
