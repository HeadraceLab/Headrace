"""The .gitignore matcher (gitignore design, section 4; tests 12-21 of section 11): base-name and anchored patterns,
directory-only patterns, last match wins with the reverse evaluation, the deepest file deciding, no re-inclusion below
an excluded directory, ** forms, the fast paths and the first-character pre-filter (differential against a plain loop
over the clones' wildcard patterns), case sensitivity, entry and path verdicts agreeing, reading stopping at a
symlinked ancestor, the cap warnings and the parse cache."""
import logging
import os
import random
import sys
from pathlib import Path

import pytest

from headrace import gitignore
from headrace.gitignore import GitignoreIndex, Pattern, parse_gitignore

# A directory of read-only clones of public repositories (each with its .git), named by HEADRACE_GITIGNORE_CLONES; the
# tests over the clones are skipped when it is not set
REPOS = Path(os.environ.get("HEADRACE_GITIGNORE_CLONES") or "/nonexistent")
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="symlinks are POSIX-only here")


def index(texts):
    return GitignoreIndex.from_texts(texts)


def write_tree(root: Path, files: dict) -> None:
    """files maps project-relative paths to contents; a path ending in / is a directory"""
    for rel, content in files.items():
        target = root / rel
        if rel.endswith("/"):
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")


# ---------- 12. Base names and anchored patterns ----------

def test_a_name_pattern_matches_at_any_depth():
    found = index({"": "frotz\n"})
    assert found.ignores_path("frotz") and found.ignores_path("a/frotz") and found.ignores_path("a/b/frotz")


def test_a_pattern_with_a_middle_slash_is_relative_to_its_file():
    found = index({"": "doc/frotz\n"})
    assert found.ignores_path("doc/frotz") and not found.ignores_path("a/doc/frotz")


def test_a_trailing_slash_pattern_matches_directories_at_any_depth():
    found = index({"": "frotz/\n"})
    assert found.ignores_path("frotz", is_dir=True) and found.ignores_path("a/frotz", is_dir=True)


def test_a_leading_slash_anchors_to_the_top():
    found = index({"": "/frotz\n"})
    assert found.ignores_path("frotz") and not found.ignores_path("a/frotz")


def test_a_nested_file_applies_below_its_directory_only():
    found = index({"sub": "/x\ny.py\n"})
    assert found.ignores_path("sub/x") and found.ignores_path("sub/d/y.py")
    assert not found.ignores_path("x") and not found.ignores_path("y.py") and not found.ignores_path("sub/d/x")


# ---------- 13. Directory-only ----------

def test_a_directory_only_pattern_does_not_match_a_file():
    found = index({"": "out/\n"})
    assert found.ignores_entry("", "out", True) and not found.ignores_entry("", "out", False)


@POSIX_ONLY
def test_a_symlinked_directory_counts_as_a_file(tmp_path):
    write_tree(tmp_path, {".gitignore": "out/\n", "real/": ""})
    os.symlink(tmp_path / "real", tmp_path / "out")
    entry = next(e for e in os.scandir(tmp_path) if e.name == "out")
    found = GitignoreIndex(tmp_path)
    assert not found.ignores_entry("", "out", entry.is_dir(follow_symlinks=False))


# ---------- 14. Last match wins ----------

def test_the_last_matching_pattern_decides_in_both_orders():
    assert not index({"": "*.log\n!important.log\n"}).ignores_path("important.log")
    assert index({"": "!important.log\n*.log\n"}).ignores_path("important.log")
    assert index({"": "*.log\n!important.log\n"}).ignores_path("other.log")


def test_a_deeper_file_overrides_the_root():
    found = index({"": "*.log\n", "keep": "!*.log\n", "keep/deep": "x.log\n"})
    assert found.ignores_path("a.log") and not found.ignores_path("keep/a.log")
    assert found.ignores_path("keep/deep/x.log") and not found.ignores_path("keep/deep/y.log")


def test_an_anchored_negation_is_relative_to_its_own_directory():
    found = index({"": "*.py\n", "pkg": "!/main.py\n"})
    assert not found.ignores_path("pkg/main.py") and found.ignores_path("pkg/sub/main.py")
    assert found.ignores_path("main.py")


def test_the_reverse_evaluation_stops_at_the_first_applying_pattern(monkeypatch):
    calls = []
    original = Pattern.match

    def counting(self, parts, name):
        calls.append(self.text)
        return original(self, parts, name)

    monkeypatch.setattr(Pattern, "match", counting)
    text = "".join(f"a{i}*b\n" for i in range(50)) + "a*z\n" + "!a*[k]z\n"   # the same tail: both are tried
    found = index({"": text})
    assert found.ignores_path("a7xz")
    assert calls == ["!a*[k]z", "a*z"]


def only(text):
    (pattern,) = parse_gitignore(text + "\n").patterns
    return pattern


def test_a_glob_whose_literal_tail_the_name_lacks_is_not_tried(monkeypatch):
    # decisions Addendum 4 and 5: the tail pre-filter of the evaluation's prototype
    calls = []
    original = Pattern.match
    monkeypatch.setattr(Pattern, "match", lambda self, parts, name: calls.append(self.text) or original(self, parts, name))
    found = index({"": "*.[Cc]ache\n[Dd]ebug*.log\n*[ab]x\n"})
    assert not found.ignores_path("Debug.txt") and calls == []
    assert found.ignores_path("Debug1.log") and calls == ["[Dd]ebug*.log"]
    assert only("*.[Cc]ache").tail == "ache" and only("d/*[ab]x").tail == "x" and only("a/**").tail == ""
    assert only("*[ab]").tail == "" and only("[Dd]ebug").tail == "ebug"
    assert only("d*/xy").tail == "xy" and only("**/a?/q").tail == "q"


def test_a_table_candidate_above_every_glob_skips_the_globs(monkeypatch):
    calls = []
    monkeypatch.setattr(Pattern, "match", lambda self, parts, name: calls.append(self.text) or True)
    found = index({"": "a*\n*\nkeep.txt\n"})
    assert found.ignores_path("keep.txt") and calls == []


# ---------- 15. No re-inclusion below an excluded directory ----------

def test_a_file_below_an_excluded_directory_cannot_be_re_included():
    found = index({"": "build/\n!build/keep.py\n"})
    assert found.ignores_path("build/keep.py")
    assert not found.ignores_entry("build", "keep.py", False)   # the entry verdict alone: the walk never gets here


def test_re_including_a_directory_then_its_file_works():
    found = index({"": "build/*\n!build/keep/\n"})
    assert not found.ignores_path("build/keep", is_dir=True) and found.ignores_path("build/other.py")
    assert not found.ignores_path("build/keep/x.py")


# ---------- 16. ** forms ----------

def test_leading_double_star():
    found = index({"": "**/foo\n**/foo/bar\n"})
    assert found.ignores_path("foo") and found.ignores_path("a/b/foo")
    assert found.ignores_entry("x/foo", "bar", False) and found.ignores_entry("", "bar", False) is False


def test_trailing_double_star_matches_everything_inside_but_not_the_directory_itself():
    found = index({"": "abc/**\n!abc/keep/\n"})
    assert not found.ignores_path("abc", is_dir=True)
    assert found.ignores_path("abc/x")
    assert not found.ignores_path("abc/keep", is_dir=True)
    assert found.ignores_path("abc/keep/f")


def test_middle_double_star_matches_zero_or_more_directories():
    found = index({"": "a/**/b\n"})
    assert found.ignores_path("a/b") and found.ignores_path("a/x/b") and found.ignores_path("a/x/y/b")
    assert not found.ignores_path("x/a/b") and not found.ignores_path("a/bb")


@pytest.mark.parametrize("text", ["**", "**/", "/**"])
def test_a_bare_double_star_ignores_every_entry(text):
    found = index({"": text + "\n"})
    assert found.ignores_path("build", is_dir=True) and found.ignores_path("abc/x", is_dir=True)
    if text != "**/":
        assert found.ignores_path("Makefile") and found.ignores_entry("abc", "x", False)
    else:
        assert not found.ignores_entry("", "Makefile", False)


def test_trailing_double_star_slash_matches_directories_below_only():
    found = index({"": "abc/**/\n"})
    assert found.ignores_entry("abc", "d", True) and not found.ignores_entry("abc", "f", False)
    assert not found.ignores_entry("", "abc", True)


# ---------- 17. Fast paths ----------

@pytest.mark.parametrize("text, hits, misses", [
    ("*.suo", ["a.suo", ".suo", "d/x.suo"], ["a.suox", "suo"]),
    ("*.user", ["App.csproj.user"], ["user"]),
    ("*~", ["a~", "~"], ["a~b"]),
    ("Thumbs*", ["Thumbs.db", "Thumbs"], ["thumbs.db", "XThumbs"]),
    ("[Bb]in", ["bin", "Bin", "d/bin"], ["BIN"]),
    ("[Tt]est[Rr]esult*", ["TestResults", "testresult.x"], ["TestResul"]),
])
def test_fast_paths_give_gits_verdicts(text, hits, misses):
    found = index({"": text + "\n"})
    for path in hits:
        assert found.ignores_path(path), (text, path)
    for path in misses:
        assert not found.ignores_path(path), (text, path)


def test_an_escaped_space_directory_name():
    found = index({"": "Generated\\ Files/\n"})
    assert found.ignores_path("Generated Files", is_dir=True) and not found.ignores_path("Generated Files")


def test_a_negated_any_depth_directory():
    found = index({"": "**/[Pp]ackages/*\n!**/[Pp]ackages/build/\n"})
    assert not found.ignores_path("src/packages/build", is_dir=True)
    assert found.ignores_path("src/Packages/x.nupkg")


def _clone_wildcard_patterns():
    patterns = set()
    if REPOS.is_dir():
        for path in REPOS.glob("*/**/.gitignore"):
            if ".git" in path.relative_to(REPOS).parts[1:]:
                continue
            try:
                parsed = parse_gitignore(path.read_bytes())
            except OSError:
                continue
            patterns.update(p.text for p in parsed.patterns if p.wildcard_chars)
    return sorted(patterns)


def _plain_loop(ignore_file, parts, name, is_dir):
    """The reference: every pattern from the last to the first, without tables or pre-filter"""
    for pattern in reversed(ignore_file.patterns):
        if pattern.dir_only and not is_dir:
            continue
        if pattern.match(parts, name):
            return not pattern.negated
    return None


def test_the_fast_paths_and_the_pre_filter_never_change_a_verdict():
    patterns = _clone_wildcard_patterns()
    if len(patterns) < 200:
        pytest.skip("the clones are not available")
    rng = random.Random(20261106)
    literal_bits = sorted({ch for text in patterns for ch in text if ch.isalnum() or ch in "._-"})
    names = []
    for text in patterns:
        plain = "".join(ch if ch not in "*?[]!/\\" else rng.choice(literal_bits) for ch in text.lstrip("!/"))
        names.append(plain or "x")
        names.append(plain.split("/")[-1] or "x")
    names += ["".join(rng.choice(literal_bits) for _ in range(rng.randint(1, 12))) for _ in range(2000 - len(names))]
    compared = mismatches = 0
    for start in range(0, len(patterns), 40):
        ignore_file = parse_gitignore("\n".join(patterns[start:start + 40]) + "\n")
        for name in names:
            for parts in ([], ["d"], ["obj", "Debug"]):
                for is_dir in (False, True):
                    want = _plain_loop(ignore_file, parts, name, is_dir)
                    got = ignore_file.last_match(parts, name, is_dir)
                    compared += 1
                    mismatches += want != got
    assert compared > 50000 and mismatches == 0


# ---------- 18. Case-sensitive ----------

def test_matching_is_case_sensitive():
    found = index({"": "Build/\n*.LOG\n"})
    assert not found.ignores_path("build", is_dir=True) and not found.ignores_path("a.log")
    assert found.ignores_path("Build", is_dir=True)


# ---------- 19. Entry and path verdicts agree; reading stops at a symlinked or missing ancestor ----------

def test_entry_and_path_verdicts_agree_on_every_path_of_a_tree(tmp_path):
    write_tree(tmp_path, {
        ".gitignore": "*.log\n/out/\ndocs/*.md\n!keep.log\n",
        "src/.gitignore": "gen/\n!x.log\n*.tmp\n",
        "src/a/.gitignore": "/b.py\n",
        "src/a/b.py": "", "src/a/c.py": "", "src/a/d.log": "", "src/x.log": "", "src/gen/g.py": "",
        "out/o.py": "", "docs/r.md": "", "docs/sub/r.md": "", "keep.log": "", "a.log": "", "src/t.tmp": "",
    })
    found = GitignoreIndex(tmp_path)
    found.begin_listing()
    stack = [""]
    walked = {}
    while stack:
        rel_dir = stack.pop()
        entries = list(os.scandir(tmp_path / rel_dir if rel_dir else tmp_path))
        found.enter(rel_dir, next((e for e in entries if e.name == ".gitignore"), None))
        for entry in entries:
            is_dir = entry.is_dir(follow_symlinks=False)
            rel = f"{rel_dir}/{entry.name}" if rel_dir else entry.name
            walked[rel] = (is_dir, found.ignores_entry(rel_dir, entry.name, is_dir))
            if is_dir and not walked[rel][1]:
                stack.append(rel)
    fresh = GitignoreIndex(tmp_path)
    for rel, (is_dir, verdict) in walked.items():
        assert fresh.ignores_path(rel, is_dir=is_dir) == verdict, rel
    assert walked["src/a/b.py"][1] and not walked["src/a/c.py"][1] and not walked["src/x.log"][1]
    assert walked["out"][1] and "out/o.py" not in walked and walked["docs/r.md"][1]
    assert not walked["docs/sub/r.md"][1] and not walked["keep.log"][1] and walked["src/t.tmp"][1]


@POSIX_ONLY
def test_ignores_path_stops_reading_at_a_symlinked_ancestor(tmp_path):
    write_tree(tmp_path, {"elsewhere/.gitignore": "x.py\n", "elsewhere/x.py": "", ".gitignore": "*.tmp\n"})
    os.symlink(tmp_path / "elsewhere", tmp_path / "link")
    found = GitignoreIndex(tmp_path)
    assert not found.ignores_path("link/x.py")
    assert found.ignores_path("link/y.tmp")          # the patterns already loaded still apply below it
    assert found.ignores_path("elsewhere/x.py")


def test_ignores_path_stops_reading_at_a_missing_ancestor(tmp_path):
    write_tree(tmp_path, {".gitignore": "*.tmp\n"})
    found = GitignoreIndex(tmp_path)
    assert not found.ignores_path("missing/x.py") and found.ignores_path("missing/x.tmp")


def test_a_file_in_place_of_a_directory_stops_the_reading(tmp_path):
    write_tree(tmp_path, {".gitignore": "*.tmp\n", "plain": ""})
    found = GitignoreIndex(tmp_path)
    assert not found.ignores_path("plain/x.py") and found.ignores_path("plain/x.tmp")


# ---------- 20. Caps reached ----------

def test_limits_reached_texts():
    long_line = "y" * 600
    deep = ["/".join(f"d{k}" for k in range(1, depth + 1)) for depth in range(1, 34)]
    texts = {"": long_line + "\n" + "".join(f"r{i}\n" for i in range(2100))}
    texts.update({path: "z\n" for path in deep})
    found = index(texts)
    found.ignores_path(deep[-1] + "/x")
    reached = found.limits_reached()
    assert reached == [
        "the .gitignore files on one path hold more than 2000 patterns; the rest were not read: .gitignore, "
        "d1/.gitignore, d1/d2/.gitignore, d1/d2/d3/.gitignore, d1/d2/d3/d4/.gitignore, ...",
        "patterns longer than 512 characters were not read: 1 in .gitignore",
    ]


def test_limits_reached_names_the_deeper_files_not_read():
    deep = ["/".join(f"d{k}" for k in range(1, depth + 1)) for depth in range(1, 34)]
    found = index({path: "z\n" for path in [""] + deep})
    found.ignores_path(deep[-1] + "/x")
    assert found.limits_reached() == [
        "more than 32 .gitignore files on one path; the deeper files were not read: "
        f"{deep[-2]}/.gitignore, {deep[-1]}/.gitignore"]


def test_one_warning_per_index_then_debug_in_the_same_process(tmp_path, caplog):
    caplog.set_level(logging.DEBUG, logger="headrace")
    write_tree(tmp_path, {".gitignore": "q" * 600 + "\n"})

    def messages(level):
        return [r.getMessage() for r in caplog.records if r.levelno == level and "longer than 512" in r.getMessage()]

    first = GitignoreIndex(tmp_path)
    first.ignores_path("a")
    first.ignores_path("b")
    assert len(messages(logging.WARNING)) == 1
    GitignoreIndex(tmp_path).ignores_path("a")
    assert len(messages(logging.WARNING)) == 1 and len(messages(logging.DEBUG)) == 1


# ---------- 21. Parse cache ----------

def _count_parses(monkeypatch):
    calls = []
    original = gitignore.parse_gitignore
    monkeypatch.setattr(gitignore, "parse_gitignore", lambda data: calls.append(1) or original(data))
    return calls


def test_an_unchanged_file_outside_the_racy_window_is_parsed_once_across_indexes(tmp_path, monkeypatch):
    target = tmp_path / ".gitignore"
    target.write_text("old\n", encoding="utf-8")
    past = target.stat().st_mtime_ns - 10 * 10 ** 9
    os.utime(target, ns=(past, past))
    calls = _count_parses(monkeypatch)
    reads = []
    original = gitignore.read_repository_file  # the one reader of repository files reads each .gitignore
    monkeypatch.setattr(gitignore, "read_repository_file",
                        lambda root, rel, kind, **options: reads.append(rel) or original(root, rel, kind, **options))
    assert GitignoreIndex(tmp_path).ignores_path("old")
    assert GitignoreIndex(tmp_path).ignores_path("old")
    assert len(calls) == 1 and len(reads) == 1


def test_a_same_size_rewrite_within_the_racy_window_is_parsed_again(tmp_path, monkeypatch):
    target = tmp_path / ".gitignore"
    target.write_text("old\n", encoding="utf-8")
    assert GitignoreIndex(tmp_path).ignores_path("old")
    stamp = target.stat().st_mtime_ns
    target.write_text("new\n", encoding="utf-8")
    os.utime(target, ns=(stamp, stamp))
    found = GitignoreIndex(tmp_path)
    assert found.ignores_path("new") and not found.ignores_path("old")


def test_the_fingerprint_alone_is_trusted_only_outside_the_racy_window():
    class Stat:
        st_mtime_ns, st_size, st_ino, st_ctime_ns = 10 ** 18, 4, 7, 10 ** 18

    window = int(gitignore.RACY_WINDOW * 1e9)
    recent = gitignore._CacheEntry(gitignore._fingerprint(Stat), Stat.st_mtime_ns, Stat.st_mtime_ns + window - 1, 4,
                                   "d", None)
    settled = gitignore._CacheEntry(gitignore._fingerprint(Stat), Stat.st_mtime_ns, Stat.st_mtime_ns + window + 1, 4,
                                    "d", None)
    assert not gitignore._trusted(recent, Stat) and gitignore._trusted(settled, Stat)


def test_a_rewrite_with_the_same_digest_reuses_the_parse(tmp_path, monkeypatch):
    target = tmp_path / ".gitignore"
    target.write_text("same\n", encoding="utf-8")
    GitignoreIndex(tmp_path).ignores_path("same")
    target.write_text("same\n", encoding="utf-8")
    calls = _count_parses(monkeypatch)
    assert GitignoreIndex(tmp_path).ignores_path("same") and calls == []


def test_the_racy_window_equals_the_incremental_scanners():
    from headrace import incremental
    assert gitignore.RACY_WINDOW == incremental.RACY_WINDOW


# ---------- signature() ----------

def test_signature_lists_the_files_the_last_listing_read(tmp_path):
    write_tree(tmp_path, {".gitignore": "a\n", "s/.gitignore": "bb\n", "t/x": ""})
    found = GitignoreIndex(tmp_path)
    found.begin_listing()
    for rel_dir in ("", "s", "t"):
        base = tmp_path / rel_dir if rel_dir else tmp_path
        found.enter(rel_dir, next((e for e in os.scandir(base) if e.name == ".gitignore"), None))
    signature = found.signature()
    assert [(path, size) for path, size, _ in signature] == [(".gitignore", 2), ("s/.gitignore", 3)]
    assert all(len(digest) == 32 for _, _, digest in signature)
    (tmp_path / "s" / ".gitignore").write_text("cc\n", encoding="utf-8")
    found.begin_listing()
    for rel_dir in ("", "s"):
        base = tmp_path / rel_dir if rel_dir else tmp_path
        found.enter(rel_dir, next((e for e in os.scandir(base) if e.name == ".gitignore"), None))
    assert found.signature()[1][2] != signature[1][2]
    assert found.ignores_entry("s", "cc", False) and not found.ignores_entry("s", "bb", False)
