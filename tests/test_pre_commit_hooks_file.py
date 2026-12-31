"""The repository's hook definition for the pre-commit framework, `.pre-commit-hooks.yaml` (ruling H1 of the R0 batch,
2026-11-21): one hook with the id `headrace` that runs `headrace pre-commit --staged` once per commit, with no file filter
that would keep it from running for a language Headrace checks. Its entry is read by the real argument parser."""
import re
import shlex
from pathlib import Path

import yaml

import _changelog
from headrace.cli import create_parser
from headrace.hooks import BACKUP_SUFFIX

ROOT = Path(__file__).resolve().parents[1]
HOOKS_FILE = ROOT / ".pre-commit-hooks.yaml"
ENTRY = "headrace pre-commit --staged"
# The keys of the hook: the four the framework requires, pass_filenames (the command reads the staged files from the
# index itself), stages (the commit stage only: at any other stage the index is not what is being checked) and the
# framework version that knows the stage by its hook name, and verbose (ruling Q6 of AZL-16: the framework shows a passing
# hook's output only then, and the output names the checks that could not measure a staged file), and always_run (the
# framework leaves deleted files out of its list and skips a hook for which no file is left, so without the key a commit
# that only deletes files, which can close a dependency cycle, would not be checked)
KEYS = {"id", "name", "entry", "language", "pass_filenames", "always_run", "stages", "minimum_pre_commit_version",
        "verbose"}
# What a project gives up that sets the key to false, as the GUIDE and the change log say it
GIVES_UP = "With `always_run: false` the framework skips the hook again for a commit that only deletes files."
# The framework's keys that would choose files: none of them is set, since the command chooses the files itself
FILE_FILTERS = {"files", "exclude", "types", "types_or", "exclude_types"}


def _hooks() -> list:
    hooks = yaml.safe_load(HOOKS_FILE.read_text(encoding="utf-8"))
    assert isinstance(hooks, list), "the hook definition file is a list of hooks"
    return hooks


def test_the_file_holds_exactly_the_one_hook():
    hooks = _hooks()
    assert len(hooks) == 1 and isinstance(hooks[0], dict), hooks
    assert set(hooks[0]) == KEYS, sorted(hooks[0])


def test_the_hook_runs_the_staged_check_once_per_commit():
    (hook,) = _hooks()
    assert hook["id"] == "headrace"
    assert isinstance(hook["name"], str) and hook["name"].strip()
    assert hook["entry"] == ENTRY
    assert hook["language"] == "python"
    assert hook["pass_filenames"] is False
    assert hook["stages"] == ["pre-commit"]
    assert hook["minimum_pre_commit_version"] == "3.2.0", "the stage is named after its Git hook since 3.2.0"
    assert hook["verbose"] is True, "the framework shows a passing hook's output only with verbose"
    assert hook["always_run"] is True, "without it the framework skips the hook for a commit that only deletes files"
    assert not FILE_FILTERS & set(hook)


def test_the_entry_is_a_command_line_headrace_accepts():
    (hook,) = _hooks()
    program, *arguments = shlex.split(hook["entry"])
    assert program == "headrace"
    args = create_parser().parse_args(arguments)
    assert args.command == "pre-commit" and args.staged is True


# ---------- GUIDE.md, "Git hooks": the framework as the other way to run the same command (ruling H1.2) ----------

def _git_hooks_section() -> str:
    text = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    start = text.index("\n## Git hooks\n")
    return text[start:text.index("\n## ", start + 1)]


def _readme_hook() -> dict:
    blocks = re.findall(r"```yaml\n(.*?)```", _git_hooks_section(), re.S)
    assert len(blocks) == 1, "the section holds one yaml block"
    config = yaml.safe_load(blocks[0])
    (repo,) = config["repos"]
    assert repo["repo"] == "local"
    (hook,) = repo["hooks"]
    return hook


def test_the_readme_block_runs_the_same_command_as_a_local_hook():
    hook = _readme_hook()
    (definition,) = _hooks()
    assert hook["id"] == definition["id"] == "headrace"
    assert hook["entry"] == definition["entry"]
    assert hook["language"] == "system"
    assert hook["pass_filenames"] is False
    assert hook["verbose"] is True == definition["verbose"]
    assert hook["always_run"] is True == definition["always_run"]


def test_the_readme_paragraph_says_so():
    text = " ".join(_git_hooks_section().split())
    for statement in (
            "Headrace's own installer and the pre-commit framework are two ways to run the same command, "
            "`headrace pre-commit --staged`, and a project uses one of them",
            "In a project where `headrace` is installed, the framework runs it as a local hook of "
            "`.pre-commit-config.yaml`",
            "The repository carries a hook definition, `.pre-commit-hooks.yaml`, with the id `headrace`, for a `repos:` "
            "entry that points at the repository",
            # review of the R0 batch, ruling R-5: what each form runs
            "A hook that the framework installs from the repository's hook definition runs Headrace as the framework "
            "installs it, the package without its optional `tree-sitter` extra, and the `repo: local` form runs the "
            "project's own installation",
            f"When the framework's hook is in place, `headrace hooks install` renames it to `pre-commit{BACKUP_SUFFIX}`, "
            "where it does not run while Headrace's hook is in place, and `headrace hooks uninstall` restores it",
            # ruling Q6 of AZL-16: why both forms set verbose
            "Both forms set `verbose: true`, as the framework shows a passing hook's output only then, so the output of the hook is shown on every run, with the `Skipped: <check>` lines of the checks that could not measure a staged file",
            "Both forms set `always_run: true`, as the framework otherwise skips the hook for a commit that only deletes "
            "files, and such a commit can close a circular dependency",
            # what always_run changes for the framework's own files and exclude
            "With it the hook also runs for a commit whose files the project's own configuration of the framework "
            "excludes, so such a commit can be refused, for example for a new circular dependency that lies wholly "
            "inside an excluded directory; `always_run: false` at the hook keeps the hook from running for it",
            GIVES_UP):
        assert statement in text, statement


def test_the_change_log_says_what_always_run_false_gives_up():
    """Beside the way back to the former answer for excluded files stands what else that way changes"""
    [entry] = [line for line in _changelog.subsection("0.1.0", "Changed").split("\n")
               if line.startswith("- **A commit that only deletes files is compared")]
    assert f"`always_run: false` at the hook gives the former answer. {GIVES_UP}" in entry


def test_the_readme_writes_no_address_of_the_repository():
    section = _git_hooks_section()
    assert not re.search(r"https?://|git@|\.git\b|github|gitea", section, re.I)


def _layout_root_files() -> set:
    """The files the GUIDE's project layout lists at the root of the repository (the entries one level down from
    headrace/ that are no directory; `LICENSE, NOTICE` names two)"""
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    block = readme.split("## Project layout", 1)[1].split("```", 2)[1]
    names = set()
    for line in block.splitlines():
        match = re.match(r"^[├└]── (\S[^#]*?)\s*(?:#.*)?$", line)
        if match and not match.group(1).endswith("/") and "/" not in match.group(1):
            names.update(name.strip() for name in match.group(1).split(","))
    return names


def test_the_readme_layout_lists_the_root_files_this_batch_adds():
    """The project layout lists the files at the root of the repository; the hook definition and MANIFEST.in, which
    carries it into the source distribution, are among them (review of the R0 batch, finding H1-L1)"""
    listed = _layout_root_files()
    assert {".pre-commit-hooks.yaml", "MANIFEST.in"} <= listed, sorted(listed)
    assert all((ROOT / name).is_file() for name in listed), sorted(listed)
