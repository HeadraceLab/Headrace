"""The CI job examples under examples/ci/ (a GitHub Actions workflow, a GitLab CI job): each parses as YAML, every
`headrace` command line in it is accepted by the program's own argument parser (so an option renamed later fails here),
the jobs run check --base with SARIF and a plain text run, and the documents list both files. Neither names an
address or an account of this project."""
import re
import shlex
from pathlib import Path

import pytest
import yaml

from headrace.cli import create_parser

ROOT = Path(__file__).resolve().parent.parent
CI = ROOT / "examples" / "ci"
FILES = ("github-actions.yml", "gitlab-ci.yml")


def _scripts(name):
    data = yaml.safe_load((CI / name).read_text(encoding="utf-8"))
    if name.startswith("github"):
        return [step["run"] for job in data["jobs"].values() for step in job["steps"] if "run" in step]
    return [line for job in data.values() if isinstance(job, dict) for line in job.get("script", [])]


def _headrace_lines(name):
    lines = [line.strip() for script in _scripts(name) for line in script.splitlines()]
    return [line for line in lines if line.startswith("headrace ")]


def test_the_examples_are_the_files_of_the_directory():
    assert sorted(path.name for path in CI.iterdir()) == sorted(FILES)


@pytest.mark.parametrize("name", FILES)
def test_every_headrace_line_is_accepted_by_the_parser(name):
    lines = _headrace_lines(name)
    assert lines
    for line in lines:
        argv = shlex.split(re.split(r"\s*(?:>|\|\|)", line)[0])[1:]
        args = create_parser().parse_args(argv)  # a usage error exits here
        assert args.command == "check", line


@pytest.mark.parametrize("name", FILES)
def test_the_job_checks_the_changed_files_with_sarif_and_a_plain_run(name):
    runs = [create_parser().parse_args(shlex.split(re.split(r"\s*(?:>|\|\|)", line)[0])[1:])
            for line in _headrace_lines(name)]
    # with a base: SARIF and the plain run; without one (no base can be found): the same over the whole tree
    for with_base in (True, False):
        pair = [args for args in runs if bool(args.base) == with_base]
        assert {args.format for args in pair} == {"sarif", "text"}, (name, with_base)
        assert all(args.plain for args in pair if args.format == "text")
    assert any("headrace.sarif" in line for line in _headrace_lines(name))


@pytest.mark.parametrize("name", FILES)
def test_the_install_line_is_the_readme_s(name):
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert "python3 -m pip install .                      # to use Headrace" in readme
    lines = [line.strip() for script in _scripts(name) for line in script.splitlines()]
    assert "python3 -m pip install ." in lines


@pytest.mark.parametrize("name", FILES)
def test_no_address_or_account_of_the_project_is_named(name):
    text = (CI / name).read_text(encoding="utf-8")
    addresses = re.findall(r"(?:https?://|git@|www\.)\S+|\b\d{1,3}(?:\.\d{1,3}){3}\b|@[\w.-]+\.\w+", text)
    assert addresses == []
    assert "headrace.ai" not in text.lower() and "headrace.git" not in text.lower()


def test_the_documents_list_both_files():
    readme = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
    assert all(f"examples/ci/{name}" in readme for name in FILES)


def test_the_github_verdict_does_not_depend_on_the_uploads():
    """A failed or skipped upload (a pull request from a fork, code scanning off, an empty log) must not skip the run
    that decides the job; the workflow runs on pull requests and pushes (review finding 10)"""
    data = yaml.safe_load((CI / "github-actions.yml").read_text(encoding="utf-8"))
    steps = data["jobs"]["headrace"]["steps"]
    uploads = [step for step in steps if "upload" in step.get("uses", "")]
    assert len(uploads) == 2 and all(step.get("continue-on-error") is True for step in uploads)
    assert steps[-1]["if"] == "${{ !cancelled() }}" and "--plain" in steps[-1]["run"]
    on = data[True] if True in data else data["on"]
    assert set(on) == {"pull_request", "push"} and on["push"] == {"branches": ["**"]}  # branches, not tags
    base_step = next(step["run"] for step in steps if step.get("name", "").startswith("Find the base"))
    assert "|| true" in base_step and 'base=""' in base_step  # a single commit or a lost commit: no base, no failure


def test_the_gitlab_job_runs_in_merge_request_and_branch_pipelines():
    job = yaml.safe_load((CI / "gitlab-ci.yml").read_text(encoding="utf-8"))["headrace"]
    conditions = [rule["if"] for rule in job["rules"]]
    assert '$CI_PIPELINE_SOURCE == "merge_request_event"' in conditions and "$CI_COMMIT_BRANCH" in conditions
    script = "\n".join(job["script"])
    assert "CI_MERGE_REQUEST_DIFF_BASE_SHA" in script and "CI_COMMIT_BEFORE_SHA" in script
    assert job["script"][-1].rstrip().endswith("fi") and "--plain" in job["script"][-1]
    assert 'then BASE=""; fi' in job["script"][-1] and job["artifacts"]["when"] == "always"


@pytest.fixture
def one_commit(tmp_path, monkeypatch):
    """A repository whose branch holds a single commit (HEAD~1 does not exist)"""
    import subprocess
    for key, value in {"GIT_CONFIG_GLOBAL": str(tmp_path / "none"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t",
                       "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.invalid"}.items():
        monkeypatch.setenv(key, value)
    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.py").write_text("A = 1\n", encoding="utf-8")
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "only"]):
        subprocess.run(["git", "-C", str(root), *argv], check=True, capture_output=True)
    return root


@pytest.mark.skipif(not __import__("shutil").which("bash"), reason="runs the step with bash")
def test_the_github_base_step_finds_no_base_on_a_single_commit_without_failing(one_commit, tmp_path):
    """bash -e, as GitHub runs a step: no base, no failure, and the checks then run over the whole tree (second
    review). Mutant: git rev-parse HEAD~1 without a fallback"""
    import subprocess
    steps = yaml.safe_load((CI / "github-actions.yml").read_text(encoding="utf-8"))["jobs"]["headrace"]["steps"]
    script = next(step["run"] for step in steps if step.get("name", "").startswith("Find the base"))
    env_file = tmp_path / "github_env"
    env = {**__import__("os").environ, "GITHUB_ENV": str(env_file), "GITHUB_BASE_REF": "",
           "PUSH_BEFORE": "0" * 40}
    result = subprocess.run(["bash", "-e", "-c", script], cwd=one_commit, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert env_file.read_text(encoding="utf-8") == "HEADRACE_BASE=\n"


def test_the_gitlab_base_lines_find_no_base_on_a_single_commit_without_failing(one_commit):
    import subprocess
    job = yaml.safe_load((CI / "gitlab-ci.yml").read_text(encoding="utf-8"))["headrace"]
    lines = job["script"][-1].splitlines()
    base = "\n".join(lines[:lines.index(next(line for line in lines if line.startswith("if [ -n \"$BASE\" ]")))])
    env = {**__import__("os").environ, "CI_MERGE_REQUEST_DIFF_BASE_SHA": "", "CI_COMMIT_BEFORE_SHA": "0" * 40}
    result = subprocess.run(["sh", "-e", "-c", base + '\nprintf "%s" "$BASE"'], cwd=one_commit, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == "", result.stderr


@pytest.mark.skipif(not __import__("shutil").which("bash"), reason="runs the steps with bash and sh")
def test_a_lost_before_commit_checks_the_whole_tree_in_both_files(one_commit, tmp_path):
    """After a force push whose old commit is gone, the base is empty (the whole tree), as the files' comments say,
    also on a branch of several commits (third review). Mutant: the commit before the last one as a fallback"""
    import os
    import subprocess
    (one_commit / "b.py").write_text("B = 1\n", encoding="utf-8")
    for argv in (["add", "-A"], ["commit", "-qm", "second"]):
        subprocess.run(["git", "-C", str(one_commit), *argv], check=True, capture_output=True)
    gone = "1" * 40
    steps = yaml.safe_load((CI / "github-actions.yml").read_text(encoding="utf-8"))["jobs"]["headrace"]["steps"]
    script = next(step["run"] for step in steps if step.get("name", "").startswith("Find the base"))
    env_file = tmp_path / "github_env"
    env = {**os.environ, "GITHUB_ENV": str(env_file), "GITHUB_BASE_REF": "", "PUSH_BEFORE": gone}
    assert subprocess.run(["bash", "-e", "-c", script], cwd=one_commit, env=env).returncode == 0
    assert env_file.read_text(encoding="utf-8") == "HEADRACE_BASE=\n"
    lines = yaml.safe_load((CI / "gitlab-ci.yml").read_text(encoding="utf-8"))["headrace"]["script"][-1].splitlines()
    base = "\n".join(lines[:lines.index(next(line for line in lines if line.startswith('if [ -n "$BASE" ]')))])
    env = {**os.environ, "CI_MERGE_REQUEST_DIFF_BASE_SHA": "", "CI_COMMIT_BEFORE_SHA": gone}
    result = subprocess.run(["sh", "-e", "-c", base + '\nprintf "%s" "$BASE"'], cwd=one_commit, env=env,
                            capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout == ""
