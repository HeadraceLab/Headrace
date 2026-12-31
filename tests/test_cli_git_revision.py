"""What the commit-time cycle check asks of git (headrace.cli_git_revision): the records of a raw diff with renames
(a copy read as an addition), the paths of the index, the base commit of a repository without one,
the untracked files, and the extractions of a revision and of the index, which leave the index as it was."""
from pathlib import Path

from headrace.cli_git_revision import (_parse_raw, extract_index, extract_revision, head_commit, index_diff,
                                     index_paths, revision_diff, untracked_paths)

from cycle_commits import git, git_env  # noqa: F401
from cycle_projects import write

A, B = "a" * 40, "b" * 40


def test_the_records_of_a_raw_diff():
    out = (f":100644 100644 {A} {B} M\0x.py\0:000000 100644 {'0' * 40} {B} A\0new.py\0"
           f":100644 000000 {A} {'0' * 40} D\0gone.py\0:100644 100644 {A} {B} R087\0old/y.py\0new/y.py\0"
           f":100644 100644 {A} {B} C075\0src.py\0copy.py\0").encode()
    found = [(c.status, c.old_path, c.path, c.old_object) for c in _parse_raw(out)]
    assert found == [("M", "x.py", "x.py", A), ("A", None, "new.py", None), ("D", "gone.py", None, A),
                     ("R", "old/y.py", "new/y.py", A), ("A", None, "copy.py", None)]


def test_the_extraction_of_a_revision_ignores_its_export_attributes(tmp_path, git_env):  # noqa: F811  (the fixture)
    repo = write(tmp_path / "repo", {".gitattributes": "hidden.py export-ignore\nsubst.py export-subst\n",
                                     "hidden.py": "H = 1\n", "subst.py": "S = '$Format:%H$'\n"})
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    extract_revision(repo, head_commit(repo), tmp_path / "out")
    assert (tmp_path / "out" / "hidden.py").read_text() == "H = 1\n"
    assert (tmp_path / "out" / "subst.py").read_text() == "S = '$Format:%H$'\n"


def test_a_repository_s_revision_index_and_extractions(tmp_path, git_env):  # noqa: F811  (the fixture)
    repo = write(tmp_path / "repo", {"a.py": "A = 1\n", "pkg/b.py": "B = 1\n"})
    git(repo, "init", "-q")
    assert head_commit(repo) is None
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    head = head_commit(repo)
    assert head and len(head) == 40
    git(repo, "mv", "pkg/b.py", "pkg/c.py")
    write(repo, {"a.py": "A = 2\n", "loose.py": "L = 1\n"})
    staged = revision_diff(repo, head, cached=True)
    assert staged.renames == {"pkg/b.py": "pkg/c.py"} and staged.new_paths == {"pkg/c.py"}
    assert revision_diff(repo, head, cached=False).new_paths == {"a.py", "pkg/c.py"}
    assert index_diff(repo).new_paths == {"a.py"}
    assert untracked_paths(repo) == {"loose.py"}
    assert index_paths(repo) == {"a.py", "pkg/c.py"}
    before = (repo / ".git" / "index").read_bytes()
    extract_revision(repo, head, tmp_path / "base")
    extract_index(repo, tmp_path / "index")
    assert (repo / ".git" / "index").read_bytes() == before
    assert sorted(p.relative_to(tmp_path / "base").as_posix() for p in (tmp_path / "base").rglob("*.py")) == [
        "a.py", "pkg/b.py"]
    assert (tmp_path / "index" / "a.py").read_text() == "A = 1\n" and (tmp_path / "index" / "pkg" / "c.py").exists()
    assert Path(tmp_path / "base" / "a.py").read_text() == "A = 1\n"
