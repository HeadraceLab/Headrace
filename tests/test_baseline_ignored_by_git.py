"""The baseline that git ignores (the designer's choice (a) of 2026-12-21, section 2): CONFIG.md says the baseline "is
committed beside the rules file", and the .headrace/.gitignore Headrace writes now keeps it trackable; a .gitignore an
older Headrace wrote (or the project's own) is never rewritten, so `headrace rules check`, `headrace baseline` when it
writes the file, and the MCP tool enforcement_status say in one line that git ignores the baseline, naming the file,
the line and the pattern as `git check-ignore -v` gives them, and a remedy that is known to work: the line
!baseline.json for the very file an older Headrace wrote, and `git add -f` everywhere (the lead's ruling of 2026-12-26:
no guess from a pattern whether a negated line would work). No line without a baseline, outside a repository, when git
does not ignore it, or when it was forced in with `git add -f` (a tracked file is not ignored). A git that cannot
answer: tests/test_baseline_git_cannot_answer.py. Real repositories under the test's temporary directory."""
import json
import os
import shlex
from pathlib import Path

import pytest

from _ignored_baseline import (BASELINE, OLDER_GITIGNORE, git as _git, git_env, make_project, of_git,  # noqa: F401
                               printed, says_no_repository)
from headrace import Headrace
from headrace.config_lint import lint_rules
from headrace.sync import HEADRACE_GITIGNORE
from headrace.tools.enforcement_tools import EnforcementStatusTool

BOTH = "(both paths from the project directory)"
# The line for the file an older Headrace wrote, and the line for every other rule
OLDER_LINE = (".headrace/baseline.json is ignored by git (.headrace/.gitignore:4: *.json), so it is not committed beside "
              "the rules file: add the line !baseline.json to .headrace/.gitignore after line 4, or commit it once with "
              f"`git add -f -- .headrace/baseline.json` {BOTH}")
OTHER_LINE = ("{rel} is ignored by git ({source}:{line}: {pattern}), so it is not committed beside the rules file: commit "
              "it once with `git add -f -- {path}`, or change that rule " + BOTH)


def _project(tmp_path, monkeypatch, capsys, **kwargs):
    return make_project(tmp_path / "p", monkeypatch, capsys, **kwargs)


def _ignored_lines(root):
    return [finding for finding in lint_rules(root) if of_git([finding["message"]])]


def _said(root):
    return [finding["message"] for finding in _ignored_lines(root)]


def _other(source, line, pattern, rel=BASELINE, path=BASELINE):
    return OTHER_LINE.format(rel=rel, source=source, line=line, pattern=pattern, path=path)


def _do_the_command(root, message):
    """The command between the backquotes of the message, split as a shell splits it and run in the project"""
    words = shlex.split(message.split("`")[1])
    assert words[:4] == ["git", "add", "-f", "--"], words
    return _git(root, *words[1:])


def _tracked(root):
    return [name.decode() for name in _git(root, "ls-files", "-z", "--cached").stdout.split(b"\0") if name]


def test_a_baseline_an_older_gitignore_ignores_is_said_in_one_line(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys)
    assert _ignored_lines(root) == [{"level": "warning", "file": BASELINE, "message": OLDER_LINE}]


def test_rules_check_prints_the_line_once(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys)
    assert of_git(printed(monkeypatch, capsys, root, "rules", "check", ".")[1]) == [f"warning: {OLDER_LINE}"]
    found = json.loads("\n".join(printed(monkeypatch, capsys, root, "rules", "check", ".", "--format", "json")[1]))
    assert [f for f in found if of_git([f["message"]])] == [{"level": "warning", "message": OLDER_LINE, "file": BASELINE}]


def test_enforcement_status_gives_the_line_in_its_rules_problems(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The MCP tool gives every warning of rules check (docs/API.md); without a problem the key is absent"""
    root = _project(tmp_path, monkeypatch, capsys)
    status = EnforcementStatusTool().execute_tool(Headrace(str(root)), {})
    assert status["rules_problems"] == [{"level": "warning", "message": OLDER_LINE, "file": BASELINE}]
    _git(root, "add", "-f", BASELINE)
    assert "rules_problems" not in EnforcementStatusTool().execute_tool(Headrace(str(root)), {})


def test_the_gitignore_headrace_writes_now_keeps_the_baseline_and_nothing_is_said(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                                  capsys):
    root = _project(tmp_path, monkeypatch, capsys, gitignore=HEADRACE_GITIGNORE)
    assert _said(root) == []
    assert _git(root, "check-ignore", "-q", BASELINE, check=False).returncode == 1


def test_a_baseline_forced_in_with_git_add_f_is_tracked_and_nothing_is_said(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys)
    _git(root, "add", "-f", BASELINE)
    assert _said(root) == []


def test_no_line_without_a_baseline(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys, baseline=False)
    assert _said(root) == []


def test_no_line_outside_a_repository(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys, repository=False)
    assert _said(root) == []


def test_config_quotes_the_two_lines_as_the_program_writes_them():
    config = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert OLDER_LINE in config and _other(".gitignore", 3, ".headrace/") in config
    assert "Headrace never rewrites an existing `.gitignore`" in config


def test_config_gives_the_ending_of_the_line_where_git_cannot_say_where_the_project_lies():
    """n101c-x1: the third form of the line, beside the two quoted whole"""
    from headrace.baseline import FROM_TOP
    config = (Path(__file__).resolve().parent.parent / "CONFIG.md").read_text(encoding="utf-8")
    assert f"`({FROM_TOP[0].format(why='it did not answer within 10 seconds')})`" in config


# ---------- the remedy is one that is known to work ----------

def test_the_line_advised_for_the_older_file_works(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """The line, where the warning says, in the very file an older Headrace wrote: git then takes the baseline"""
    root = _project(tmp_path, monkeypatch, capsys)
    assert _said(root) == [OLDER_LINE]
    lines = OLDER_GITIGNORE.splitlines()
    lines.insert(4, "!baseline.json")
    (root / ".headrace" / ".gitignore").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert _said(root) == []
    _git(root, "add", ".headrace")
    assert BASELINE in _tracked(root)


@pytest.mark.parametrize("own, project, tracked, source, line, pattern", [
    pytest.param(None, "build/\n.headrace/\n", False, ".gitignore", 2, ".headrace/", id="the-directory"),
    pytest.param(None, "build/\n.headrace/\n", True, ".gitignore", 2, ".headrace/", id="with-a-tracked-rules-file"),
    pytest.param(None, ".headrace/*\n", False, ".gitignore", 1, ".headrace/*", id="its-contents"),
    pytest.param(None, ".headrace/**\n", False, ".gitignore", 1, ".headrace/**", id="all-below-it"),
    pytest.param(None, "build/\n.headrace/baseline.json\n", False, ".gitignore", 2, ".headrace/baseline.json",
                 id="the-file"),
    pytest.param("*\n", None, False, ".headrace/.gitignore", 1, "*", id="a-star-in-the-headrace-directory"),
    pytest.param("# ours\n" + OLDER_GITIGNORE, None, False, ".headrace/.gitignore", 5, "*.json",
                 id="an-older-file-someone-changed")])
def test_every_other_rule_gets_the_command_that_works_and_no_guess(tmp_path, git_env, monkeypatch, capsys, own, project,  # noqa: F811
                                                                   tracked, source, line, pattern):
    """No negated line is advised and nothing is said of what the pattern ignores (n101a-4: `.headrace/*` does not
    ignore the directory); doing the command ends the warning"""
    root = _project(tmp_path, monkeypatch, capsys, gitignore=own)
    if project is not None:
        (root / ".gitignore").write_text(project, encoding="utf-8")
    if tracked:
        _git(root, "add", "-f", ".headrace/rules.yaml")
    said = _said(root)
    assert said == [_other(source, line, pattern)]
    _do_the_command(root, said[0])
    assert BASELINE in _tracked(root) and _said(root) == []


@pytest.mark.parametrize("name, path", [
    ("known findings.json", "'.headrace/known findings.json'"),
    ("known[1].json", "':(literal).headrace/known[1].json'"),
    ("a*b.json", "':(literal).headrace/a*b.json'"),
    ("$HOME.json", "'.headrace/$HOME.json'")])
def test_the_command_is_written_for_a_shell_and_names_that_file_alone(tmp_path, git_env, monkeypatch, capsys, name, path):  # noqa: F811
    """n101a-5, n101a-x1: the path is quoted, and one that git would read as a pattern is named literally, so that the
    command adds the baseline and no file beside it that the pattern would match"""
    if "*" in name and os.name == "nt":
        pytest.skip("no such name on Windows")
    rel = f".headrace/{name}"
    root = _project(tmp_path, monkeypatch, capsys, file=rel)
    for beside in ("known1.json", "axb.json"):
        (root / ".headrace" / beside).write_text("{}\n", encoding="utf-8")
    said = _said(root)
    assert said == [_other(".headrace/.gitignore", 4, "*.json", rel=rel, path=path)]
    _do_the_command(root, said[0])
    assert _tracked(root) == [rel] and _said(root) == []


@pytest.mark.skipif(os.name == "nt", reason="no such names on Windows")
@pytest.mark.parametrize("name, beside", [("known[1].json", "known1.json"), ("a*b.json", "axb.json"),
                                          ("q?.json", "qx.json")])
def test_a_tracked_file_the_name_would_match_is_not_taken_for_the_baseline(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                           capsys, name, beside):
    """n101b-2: git check-ignore reads the name as a pattern where it asks its index, so a tracked neighbour made git
    say that the baseline is not ignored; it takes no sign for a literal name (measured, git 2.54.0)"""
    rel = f".headrace/{name}"
    root = _project(tmp_path, monkeypatch, capsys, file=rel)
    (root / ".headrace" / beside).write_text("{}\n", encoding="utf-8")
    _git(root, "add", "-f", f".headrace/{beside}")
    said = _said(root)
    assert said == [_other(".headrace/.gitignore", 4, "*.json", rel=rel, path=f"':(literal){rel}'")]
    _do_the_command(root, said[0])
    assert _tracked(root) == sorted([rel, f".headrace/{beside}"]) and _said(root) == []


@pytest.mark.skipif(os.name == "nt", reason="no such names on Windows")
@pytest.mark.parametrize("name, shown", [("known\nfindings.json", "known\\nfindings.json"),
                                         ("known\tfindings.json", "known\\tfindings.json"),
                                         ("known\u200bfindings.json", "known\\u200bfindings.json")])
def test_a_name_that_cannot_be_written_in_a_command_gets_none(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                              name, shown):
    """n101b-5: such a character is printed as an escape, which a shell would take for other characters"""
    rel = f".headrace/{name}"
    root = make_project(tmp_path / "p", monkeypatch, capsys, baseline=False)
    with open(root / ".headrace" / "rules.yaml", "a", encoding="utf-8") as rules:
        rules.write("baseline:\n  file: " + json.dumps(rel) + "\n")
    printed_by_baseline = of_git(printed(monkeypatch, capsys, root, "baseline", ".")[1])
    line = ("{rel} is ignored by git (.headrace/.gitignore:4: *.json), so it is not committed beside the rules file: "
            "change that rule (no command is given: the name holds a character that cannot be written in one here; the "
            "file of the rule from the project directory)")
    assert _said(root) == [line.format(rel=rel)]
    assert printed_by_baseline == ["warning: " + line.format(rel=f".headrace/{shown}")]


def test_a_name_that_begins_with_a_colon_is_a_path_in_the_question_and_in_the_command(tmp_path, git_env, monkeypatch,  # noqa: F811
                                                                                      capsys):
    """n101a-x2: git reads a leading : as the start of its own signs of a path"""
    if os.name == "nt":
        pytest.skip("no such name on Windows")
    root = _project(tmp_path, monkeypatch, capsys, gitignore=None, file=":known.json")
    (root / ".gitignore").write_text("*.json\n", encoding="utf-8")
    said = _said(root)
    assert said == [_other(".gitignore", 1, "*.json", rel=":known.json", path="':(literal):known.json'")]
    _do_the_command(root, said[0])
    assert _tracked(root) == [":known.json"] and _said(root) == []


def test_a_baseline_at_the_top_of_a_project_in_an_ignored_directory(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    """n101a-5: the rule ignores a directory above the project, where no line of the project helps"""
    top = tmp_path / "top"
    top.mkdir()
    _git(top, "init", "-q")
    (top / ".gitignore").write_text("tools/\n", encoding="utf-8")
    root = make_project(top / "tools" / "x", monkeypatch, capsys, repository=False, gitignore=None, file="quality.json")
    said = _said(root)
    assert said == [_other("../../.gitignore", 1, "tools/", rel="quality.json", path="quality.json")]
    _do_the_command(root, said[0])
    assert _tracked(top) == ["tools/x/quality.json"] and _said(root) == []


# ---------- both paths from one place ----------

def test_a_project_below_the_top_of_its_repository_reads_both_paths_from_its_own_directory(tmp_path, git_env,  # noqa: F811
                                                                                           monkeypatch, capsys):
    """n101a-7: git counts the ignore file from the top of the repository (sub/.headrace/.gitignore), the sentence
    counted the baseline from the project; now both count from the project, and it says so"""
    top = tmp_path / "top"
    top.mkdir()
    _git(top, "init", "-q")
    root = make_project(top / "sub", monkeypatch, capsys, repository=False)
    assert _said(root) == [OLDER_LINE]
    (root / ".headrace" / ".gitignore").unlink()
    (top / ".gitignore").write_text("\n*.json\n", encoding="utf-8")
    said = _said(root)
    assert said == [_other("../.gitignore", 2, "*.json")]
    _do_the_command(root, said[0])
    assert _tracked(top) == ["sub/.headrace/baseline.json"]


def test_the_user_s_own_excludes_file_is_named_by_its_whole_path(tmp_path, git_env, monkeypatch, capsys):  # noqa: F811
    root = _project(tmp_path, monkeypatch, capsys, gitignore=None)
    (git_env / "git").mkdir()
    (git_env / "git" / "ignore").write_text(".headrace/\n", encoding="utf-8")
    source = (git_env / "git" / "ignore").as_posix()
    assert _said(root) == [f"{BASELINE} is ignored by git ({source}:1: .headrace/), so it is not committed beside the "
                           f"rules file: commit it once with `git add -f -- {BASELINE}`, or change that rule (the path of "
                           "the command from the project directory)"]


# ---------- headrace baseline ----------

@pytest.mark.parametrize("gitignore", ["file", "directory"])
def test_headrace_baseline_says_the_line_rules_check_says(tmp_path, git_env, monkeypatch, capsys, gitignore):  # noqa: F811
    """The command that writes the file says that git ignores it, in the line `headrace rules check` prints: when it
    creates the baseline, and each time it writes it again"""
    root = _project(tmp_path, monkeypatch, capsys, baseline=False,
                    gitignore=OLDER_GITIGNORE if gitignore == "file" else None)
    if gitignore == "directory":
        (root / ".gitignore").write_text(".headrace/\n", encoding="utf-8")
        _git(root, "add", "-f", ".headrace/rules.yaml")

    def said(*arguments):
        status, lines = printed(monkeypatch, capsys, root, *arguments)
        assert status == 0, lines
        return of_git(lines)
    created = said("baseline", ".")
    checked = said("rules", "check", ".")
    assert len(checked) == 1 and checked[0].startswith("warning: "), checked
    assert created == checked
    assert said("baseline", ".", "--update") == checked
    assert said("baseline", ".", "--force") == checked
    _git(root, "add", "-f", BASELINE)
    assert said("baseline", ".", "--update") == []


@pytest.mark.parametrize("repository, gitignore", [(True, HEADRACE_GITIGNORE), (True, None), (False, OLDER_GITIGNORE)])
def test_headrace_baseline_says_nothing_where_git_does_not_ignore_it(tmp_path, git_env, monkeypatch, capsys,  # noqa: F811
                                                                     repository, gitignore):
    root = _project(tmp_path, monkeypatch, capsys, repository=repository, gitignore=gitignore, baseline=False)
    status, lines = printed(monkeypatch, capsys, root, "baseline", ".")
    assert status == 0 and of_git(lines) == [] and (root / BASELINE).is_file()


def test_the_tests_ask_a_git_closed_against_the_machine(tmp_path, monkeypatch, request):
    """The one fixture of these tests: a user's own ignore file, which git reads from the home directory without any
    configuration, a global configuration that names one, and the GIT_ variables a hook runs with change nothing"""
    user = tmp_path / "user"
    (user / ".config" / "git").mkdir(parents=True)
    (user / ".config" / "git" / "ignore").write_text(".headrace/\n", encoding="utf-8")
    (user / ".gitconfig").write_text(f"[core]\n\texcludesFile = {(user / '.config/git/ignore').as_posix()}\n",
                                     encoding="utf-8")
    for key, value in {"HOME": user, "USERPROFILE": user, "XDG_CONFIG_HOME": user / ".config",
                       "GIT_CONFIG_GLOBAL": user / ".gitconfig", "GIT_DIR": user / "nothing",
                       "GIT_INDEX_FILE": user / "index", "GIT_WORK_TREE": user,
                       "GIT_CEILING_DIRECTORIES": ""}.items():
        monkeypatch.setenv(key, str(value))
    request.getfixturevalue("git_env")
    root = tmp_path / "p"
    (root / ".headrace").mkdir(parents=True)
    _git(root, "init", "-q")
    assert _git(root, "check-ignore", "-q", BASELINE, check=False).returncode == 1


def test_the_tests_see_no_repository_above_their_own_directory(tmp_path, git_env):  # noqa: F811
    """n101b-9: with the temporary directory inside a checkout, "no repository" would be asked of that checkout"""
    assert os.environ["GIT_CEILING_DIRECTORIES"] == str(tmp_path)
    (tmp_path / "p").mkdir()
    _git(tmp_path, "init", "-q")
    assert says_no_repository(tmp_path / "p")
