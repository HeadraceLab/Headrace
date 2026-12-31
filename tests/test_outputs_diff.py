"""scripts/outputs_diff.py (guard 2 of the systemic guards): its usage; the comparison of two checkouts itself runs the
conformance projects twice and is shown in the stream's report (main against the branch: 0 outputs differ)."""
import importlib.util
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "outputs_diff.py"


def _module():
    spec = importlib.util.spec_from_file_location("outputs_diff", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_without_two_checkouts_it_prints_its_usage(capsys):
    assert _module().main(["outputs_diff.py"]) == 2
    assert "outputs_diff.py <base worktree> <head worktree>" in capsys.readouterr().out


def _checkout(path: Path, frozen: bytes) -> str:
    """A git checkout at path holding the frozen table, with one commit: its full sha"""
    (path / "tests" / "conformance").mkdir(parents=True)
    (path / "tests" / "conformance" / "second_opinion_base.json").write_bytes(frozen)
    git = ["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(git[:3] + ["init", "-q"], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "base"], check=True)
    return subprocess.run(git[:3] + ["rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def test_its_last_line_says_how_many_outputs_were_compared_and_which_commits(tmp_path, monkeypatch, capsys):
    # The designer's note 1 on the gate's statement (2026-12-05 (3)): "Record how many frozen outputs were compared and
    # which commit was the merge base." The conformance projects are not run here: each side's texts are given
    module = _module()
    root = Path(__file__).resolve().parents[1]
    frozen = (root / "tests" / "conformance" / "second_opinion_base.json").read_bytes()
    base = tmp_path / "base"
    base_sha = _checkout(base, frozen)
    head_sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    texts = {base.resolve(): {"a": "one\n", "b": "two\n"}, root: {"a": "one\n", "b": "two\n", "c": "three\n"}}
    monkeypatch.setattr(module, "_texts", lambda side, head, scratch: texts[side])
    code = module.main(["outputs_diff.py", str(base), str(root)])
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("1 outputs differ; 1 unannounced or with stray lines; "), last  # the line the gate reads
    assert last.endswith(f"; 3 outputs compared, the base {base_sha[:8]} against the head "
                         f"{head_sha[:8] or 'not a git checkout'}"), last
    assert code == 1


def test_an_output_the_head_no_longer_makes_is_counted_as_compared(tmp_path, monkeypatch, capsys):
    # "how many frozen outputs were compared": the outputs of both sides, so one the base made and the head no longer
    # makes counts too (it is also one that differs)
    module = _module()
    root = Path(__file__).resolve().parents[1]
    base = tmp_path / "base"
    _checkout(base, (root / "tests" / "conformance" / "second_opinion_base.json").read_bytes())
    texts = {base.resolve(): {"a": "one\n", "b": "two\n", "gone": "three\n"}, root: {"a": "one\n", "b": "two\n"}}
    monkeypatch.setattr(module, "_texts", lambda side, head, scratch: texts[side])
    module.main(["outputs_diff.py", str(base), str(root)])
    last = capsys.readouterr().out.splitlines()[-1]
    assert last.startswith("1 outputs differ; "), last
    assert "; 3 outputs compared, the base " in last, last


def test_a_side_that_is_no_git_checkout_is_named_so_on_its_last_line(tmp_path, monkeypatch, capsys):
    # The second look at gate-statement, L2: where a side is no git checkout the last line names it in words ("the base
    # not a git checkout"), never by an empty word that reads as a commit left out. GIT_CEILING_DIRECTORIES keeps git
    # from finding a repository above the temporary directory
    module = _module()
    root = Path(__file__).resolve().parents[1]
    base = tmp_path / "base"
    (base / "tests" / "conformance").mkdir(parents=True)
    (base / "tests" / "conformance" / "second_opinion_base.json").write_bytes(
        (root / "tests" / "conformance" / "second_opinion_base.json").read_bytes())
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    texts = {base.resolve(): {"a": "one\n"}, root: {"a": "one\n"}}
    monkeypatch.setattr(module, "_texts", lambda side, head, scratch: texts[side])
    assert module.main(["outputs_diff.py", str(base), str(root)]) == 0
    last = capsys.readouterr().out.splitlines()[-1]
    head_sha = subprocess.run(["git", "-C", str(root), "rev-parse", "--short=8", "HEAD"], capture_output=True,
                              text=True).stdout.strip()
    assert last == f"0 outputs differ; 0 unannounced or with stray lines; 1 outputs compared, the base not a git " \
                   f"checkout against the head {head_sha or 'not a git checkout'}", last
