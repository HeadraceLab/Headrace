"""Agreement with `git check-ignore` (gitignore design, section 9 item 2; tests 27 and 28 of section 11), made
deterministic: Git runs with no system or global configuration (GIT_CONFIG_NOSYSTEM, an empty GIT_CONFIG_GLOBAL, HOME
and XDG_CONFIG_HOME in a scratch directory), core.excludesFile empty, core.ignorecase false, core.quotepath false,
`--no-index -v -n -z --stdin`; a path is ignored when its pattern field is non-empty and does not start with ! (with -v
Git also prints the paths whose last match is a negation). For the read-only clones Git's directory is a scratch
repository made with `git init --template=` (GIT_DIR) and the clone is only its work tree, so nothing is written into a
clone and no .git/info/exclude of a clone is read. Names are ASCII and never differ only in case."""
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from headrace.gitignore import GitignoreIndex

GIT = shutil.which("git")
# A directory of read-only clones of public repositories (each with its .git), named by HEADRACE_GITIGNORE_CLONES; the
# tests over the clones are skipped when it is not set
REPOS = Path(os.environ.get("HEADRACE_GITIGNORE_CLONES") or "/nonexistent")

pytestmark = pytest.mark.skipif(GIT is None, reason="git is not installed")


def _git_env(scratch: Path) -> dict:
    home = scratch / "home"
    home.mkdir(parents=True, exist_ok=True)
    empty = scratch / "empty-config"
    empty.write_text("", encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=str(empty), HOME=str(home), XDG_CONFIG_HOME=str(home),
               LC_ALL="C")
    return env


def git_ignored(work_tree: Path, paths, scratch: Path, git_dir: Path = None) -> set:
    """The paths Git ignores, from one deterministic check-ignore run; each path goes in with ./ in front, so a
    leading : is not read as pathspec magic, and comes out without it"""
    env = _git_env(scratch)
    if git_dir is not None:
        env.update(GIT_DIR=str(git_dir), GIT_WORK_TREE=str(work_tree))
    done = subprocess.run([GIT, "-c", "core.excludesFile=", "-c", "core.ignorecase=false", "-c", "core.quotepath=false",
                           "check-ignore", "--no-index", "-v", "-n", "-z", "--stdin"],
                          cwd=work_tree, env=env, input="".join(f"./{path}\0" for path in paths), capture_output=True, text=True,
                          encoding="utf-8", errors="surrogateescape")
    assert done.returncode in (0, 1), done.stderr
    fields = done.stdout.split("\0")
    ignored = set()
    for k in range(0, len(fields) - 3, 4):
        pattern, path = fields[k + 2], fields[k + 3]
        if pattern and not pattern.startswith("!"):
            ignored.add(path[2:] if path.startswith("./") else path)
    return ignored


def init_repo(path: Path, scratch: Path) -> None:
    subprocess.run([GIT, "init", "-q", "--template=", str(path)], env=_git_env(scratch), check=True)


def walk_entries(root: Path):
    """(project-relative path, is_dir) of every entry below root except .git, directories included"""
    found = []
    stack = [""]
    while stack:
        rel_dir = stack.pop()
        with os.scandir(root / rel_dir if rel_dir else root) as listing:
            for entry in listing:
                if entry.name == ".git":
                    continue
                rel = f"{rel_dir}/{entry.name}" if rel_dir else entry.name
                is_dir = entry.is_dir(follow_symlinks=False)
                found.append((rel, is_dir))
                if is_dir:
                    stack.append(rel)
    return found


def disagreements(root: Path, scratch: Path, git_dir: Path = None):
    entries = walk_entries(root)
    want = git_ignored(root, [rel for rel, _ in entries], scratch, git_dir)
    index = GitignoreIndex(root)
    return [(rel, rel in want) for rel, is_dir in entries if index.ignores_path(rel, is_dir=is_dir) != (rel in want)]


def make_tree(root: Path, names, depth: int, files_per_dir: int, rng: random.Random) -> None:
    def fill(directory: Path, level: int):
        for name in rng.sample(names, files_per_dir):
            (directory / name).write_text("", encoding="utf-8")
        if level < depth:
            for name in rng.sample(names, 3):
                child = directory / ("d" + name)
                child.mkdir(exist_ok=True)
                fill(child, level + 1)
    fill(root, 0)


# ---------- 27. A fixed corpus of every supported form ----------

ROOT_CORPUS = r"""
# comment
\#hash
*.log
!keep.log
*.tmp
*.bak \
/top-only
doc/frotz
frotz/
**/deep
**/x/inner
abc/**
!abc/keep/
a/**/b
a/**/**/c
**
!**
[Dd]ebug*/
[Bb]in/
x[0-9]y
x[!0-9]z
x[^a]w
[]]q
[z-a]r
q[a-c-e]s
[[:digit:]]n
[[:alpha:][:digit:]]m
[[:abc]p
foo[
bar\
\!bang
\*star
lit\?eral
*~
Thumbs*
*.suo
.vs/
*.[oa]
out?/
gen*/
!gen-keep/
a**b
**z
!/c/ok.tmp
""".lstrip("\n")

NESTED_CORPUS = {
    "c": "*.py\n!/main.py\n/sub/\nnested?\n!*.log\n",
    "c/deeper": "!*.py\n*.txt\n/local/\n",
}

CORPUS_TREE = [
    "#hash", "keep.log", "a.log", "c/x.log", "b.tmp", "c/ok.tmp", "f.bak ", "top-only", "c/top-only", "doc/frotz",
    "c/doc/frotz", "frotz/", "c/frotz/", "c/frotz.f", "deep", "c/deep/", "c/x/inner", "abc/x", "abc/keep/f",
    "abc/keep/", "a/b", "a/x/y/b", "a/c", "a/q/c", "Debug1/", "debug/", "Debug.txt", "bin/", "Bin/x", "x5y", "xay",
    "xaz", "x5z", "xbw", "xaw", "]q", "zr", "ar", "q-s", "qds", "qbs", "7n", "an", "5m", "_m", "[p", "cp", "foo[",
    "bar", "!bang", "*star", "lit?eral", "litxeral", "f~", "Thumbs.db", "App.suo", ".vs/", "m.o", "m.a", "m.c",
    "out1/", "out/", "genx/", "gen-keep/", "axxb", "xz", "c/main.py", "c/util.py", "c/sub/", "c/sub/main.py",
    "c/nested1", "c/a.log", "c/deeper/z.py", "c/deeper/z.txt", "c/deeper/local/", "c/deeper/main.py",
    "c/deeper/x.log", "src/a.py", "src/b.txt",
]


@pytest.mark.parametrize("negate_all", [False, True])
def test_a_fixed_corpus_agrees_with_git(tmp_path, negate_all):
    root = tmp_path / "repo"
    root.mkdir()
    init_repo(root, tmp_path)
    corpus = ROOT_CORPUS if negate_all else ROOT_CORPUS.replace("**\n!**\n", "")
    (root / ".gitignore").write_text(corpus, encoding="utf-8")
    for rel in CORPUS_TREE:
        target = root / rel
        if rel.endswith("/"):
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("", encoding="utf-8")
    for rel_dir, text in NESTED_CORPUS.items():
        (root / rel_dir).mkdir(parents=True, exist_ok=True)
        (root / rel_dir / ".gitignore").write_text(text, encoding="utf-8")
    found = disagreements(root, tmp_path)
    assert found == []
    entries = walk_entries(root)
    ignored = sum(GitignoreIndex(root).ignores_path(rel, is_dir=is_dir) for rel, is_dir in entries)
    assert 0 < ignored < len(entries) or negate_all


@pytest.mark.skipif(sys.platform == "win32", reason="names with : are POSIX-only here")
def test_names_that_start_with_a_colon_reach_git_as_paths(tmp_path):
    # review of 3544dd3, L3: a path given to check-ignore as is reads a leading : as pathspec magic
    root = tmp_path / "repo"
    root.mkdir()
    init_repo(root, tmp_path)
    (root / ".gitignore").write_text(":*\n!:keep\n", encoding="utf-8")
    for name in (":x", ":]7", ":keep", "plain"):
        (root / name).write_text("", encoding="utf-8")
    assert git_ignored(root, [":x", ":]7", ":keep", "plain"], tmp_path) == {":x", ":]7"}
    assert disagreements(root, tmp_path) == []


# ---------- 28. Random patterns of the supported set ----------

NAME_BITS = ["a", "b", "c", "ab", "ba", "a.c", "b_d", "c.a", "x1", "y2", "ab.c", "q"]
COMPONENT_BITS = ["a", "b", "c", "x", "y", ".", "_", "1", "2", "d", "*", "*", "?", "[ab]", "[!a]", "[a-c]", "[^b]",
                  "[0-9]", "\\a"]


def _random_component(rng):
    return "".join(rng.choice(COMPONENT_BITS) for _ in range(rng.randint(1, 4)))


def _random_pattern(rng):
    count = rng.choice([1, 1, 1, 2, 2, 3])
    components = ["**" if rng.random() < 0.15 else _random_component(rng) for _ in range(count)]
    text = "/".join(components)
    if rng.random() < 0.2:
        text = "/" + text
    if rng.random() < 0.2:
        text += "/"
    if rng.random() < 0.2:
        text = "!" + text
    return text


@pytest.mark.parametrize("seed", range(3))
def test_random_patterns_agree_with_git(tmp_path, seed):
    rng = random.Random(20261106 + seed)
    root = tmp_path / "repo"
    root.mkdir()
    init_repo(root, tmp_path)
    make_tree(root, NAME_BITS, depth=3, files_per_dir=5, rng=rng)
    directories = sorted(rel for rel, is_dir in walk_entries(root) if is_dir)
    nested = rng.sample(directories, 2)
    patterns = [_random_pattern(rng) for _ in range(300)]
    (root / ".gitignore").write_text("\n".join(patterns[:200]) + "\n", encoding="utf-8")
    (root / nested[0] / ".gitignore").write_text("\n".join(patterns[200:250]) + "\n", encoding="utf-8")
    (root / nested[1] / ".gitignore").write_text("\n".join(patterns[250:]) + "\n", encoding="utf-8")
    assert disagreements(root, tmp_path) == []


# ---------- The clones: every entry of every clone ----------

def _clones():
    return sorted(path for path in REPOS.iterdir() if (path / ".git").exists()) if REPOS.is_dir() else []


@pytest.mark.skipif(not _clones(), reason="the clones are not available")
def test_every_entry_of_every_clone_agrees_with_git(tmp_path):
    init_repo(tmp_path / "scratch", tmp_path)
    git_dir = tmp_path / "scratch" / ".git"
    checked, found = 0, {}
    for clone in _clones():
        mismatches = disagreements(clone, tmp_path, git_dir)
        checked += len(walk_entries(clone))
        if mismatches:
            found[clone.name] = mismatches[:10]
    assert found == {}
    assert checked > 10000
