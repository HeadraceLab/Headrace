"""The pre-commit hook for C#: `headrace pre-commit --staged` checks the staged .cs files of a C# repository (naming
after the .NET guidelines, and the layer rules through using directives resolved by the project index), judges the
staged content rather than the working tree, leaves the .csproj and .sln files and the .cshtml and .razor views alone,
and fails on a staged layer violation."""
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
    "App.sln": ('Microsoft Visual Studio Solution File, Format Version 12.00\r\n'
                'Project("{FAE04EC0-301F-11D3-BF4B-00C04F79EFBC}") = "Bad_Project", "App.csproj", "{1}"\r\nEndProject\r\n'),
    "App.csproj": '<Project Sdk="Microsoft.NET.Sdk">\n  <PropertyGroup><RootNamespace>bad_namespace</RootNamespace>'
                  '</PropertyGroup>\n</Project>\n',
    ".headrace/rules.yaml": RULES,
    "src/Models/Widget.cs": "namespace App.Models;\n\npublic class bad_type\n{\n    public void bad_name() { }\n}\n",
    "src/Services/Mailer.cs": "namespace App.Services;\n\npublic class Mailer\n{\n    public void Send() { }\n}\n",
    "src/Views/Home.cs": "namespace App.Views;\n\npublic class Home { }\n",
    "Views/Index.cshtml": "@{ class bad_view { } }\n",
    "Pages/Counter.razor": "@code { class bad_component { } }\n",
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


def test_pre_commit_checks_staged_csharp_files(tmp_path, git_env, monkeypatch, capsys):
    repo = _staged_repo(tmp_path, monkeypatch)
    # The working tree differs from the index: the staged content is judged
    _write(repo, {"src/Models/Widget.cs": "namespace App.Models;\n\npublic class Widget { }\n"})
    assert cli.main() == 0
    out = capsys.readouterr().out
    assert "src/Models/Widget.cs" in out
    assert "class name 'bad_type'" in out and "function name 'bad_name'" in out
    assert "App.csproj" not in out and "App.sln" not in out and "bad_namespace" not in out and "Bad_Project" not in out
    assert "bad_view" not in out and "bad_component" not in out


def test_pre_commit_fails_on_a_staged_layer_violation(tmp_path, git_env, monkeypatch, capsys):
    """A staged file of the views layer that uses the services layer through a using directive fails the hook"""
    repo = _staged_repo(tmp_path, monkeypatch)
    _write(repo, {"src/Views/Page.cs": "using App.Services;\n\nnamespace App.Views;\n\npublic class Page\n{\n"
                                       "    public void Send(Mailer m) { }\n}\n"})
    _git(repo, "add", "src/Views/Page.cs")
    code = cli.main()
    out = capsys.readouterr()
    assert code == 1, out.out + out.err
    assert "src/Views/Page.cs" in out.out + out.err
    assert "dependency from the 'views' layer on the 'services' layer is forbidden" in out.out + out.err
