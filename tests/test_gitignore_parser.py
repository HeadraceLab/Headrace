"""The .gitignore parser (gitignore design, sections 2 and 3; tests 1-11 of section 11): Git's line rules, negation,
directory-only and anchored patterns, wildcards with Git's wildmatch rules where they differ from fnmatch, runs of **
collapsed, the classification that feeds the fast paths, the caps per ancestor chain, decoding, and files that are
not regular files. Every verdict here was checked against `git check-ignore` (test_gitignore_git_agreement.py runs a
corpus of the same forms against Git itself)."""
import logging
import os
import sys

import pytest

from headrace import gitignore
from headrace.gitignore import GitignoreIndex, parse_gitignore

IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0
POSIX_ONLY = pytest.mark.skipif(sys.platform == "win32", reason="names with * ? \\ or trailing spaces, FIFOs and "
                                                                 "symlinks are POSIX-only here")


def ignored(text, path, is_dir=False, texts=None):
    """The verdict for the project-relative path with text as the root .gitignore (and texts for nested files)"""
    files = {"": text}
    files.update(texts or {})
    return GitignoreIndex.from_texts(files).ignores_path(path, is_dir=is_dir)


def only(text):
    """The single pattern that text yields"""
    patterns = parse_gitignore(text).patterns
    assert len(patterns) == 1, patterns
    return patterns[0]


# ---------- 1. Blank lines and comments ----------

def test_blank_lines_and_comments_yield_nothing():
    assert parse_gitignore("\n\n# a comment\n   \n#*.py\n").patterns == []
    assert not ignored("# x\n", "# x") and not ignored("#x\n", "#x")


def test_an_escaped_hash_starts_a_literal_pattern():
    assert ignored("\\#x\n", "#x")
    assert not ignored("\\#x\n", "x")


# ---------- 2. Line rules, in order ----------

def test_a_trailing_cr_is_dropped_before_the_trailing_spaces():
    assert ignored("*.log \r\n", "a.log")
    assert ignored("*.py\r\n", "a.py")


@POSIX_ONLY
def test_an_escaped_trailing_space_is_kept():
    assert ignored("foo\\ \n", "foo ")
    assert not ignored("foo\\ \n", "foo")
    assert ignored("foo\\  \n", "foo ")        # the unescaped space after it is dropped


@POSIX_ONLY
def test_leading_spaces_are_kept():
    assert ignored("  x\n", "  x")
    assert not ignored("  x\n", "x")


def test_a_line_is_cut_at_its_first_nul():
    assert ignored("foo\0bar\n", "foo")
    assert not ignored("foo\0bar\n", "foobar")


# ---------- 3. Negation ----------

def test_a_leading_bang_negates_and_an_escaped_one_is_literal():
    assert only("!x").negated is True
    assert only("\\!x").negated is False
    assert ignored("\\!x\n", "!x")
    assert not ignored("*\n!x\n", "x") and ignored("*\n!x\n", "y")


def test_a_bare_bang_a_bare_slash_and_an_empty_line_yield_nothing():
    assert parse_gitignore("!\n/\n\n").patterns == []
    assert not ignored("!\n/\n\n", "x") and not ignored("!\n/\n\n", "x", is_dir=True)


# ---------- 4. Directory-only ----------

def test_one_trailing_slash_marks_a_directory_only_pattern():
    pattern = only("build/")
    assert pattern.dir_only is True and pattern.anchored is False
    assert ignored("build/\n", "build", is_dir=True)
    assert not ignored("build/\n", "build")
    assert ignored("build/\n", "build/x.py")


def test_an_empty_component_matches_nothing():
    for text in ("a//b", "foo//", "//foo"):
        assert not ignored(text + "\n", "a/b") and not ignored(text + "\n", "foo", is_dir=True)
        assert not ignored(text + "\n", "foo") and not ignored(text + "\n", "a/foo")


# ---------- 5. Anchoring ----------

@pytest.mark.parametrize("text", ["/x", "a/b", "**/x", "a/**", "/x/"])
def test_a_slash_at_the_start_or_in_the_middle_anchors(text):
    assert only(text).anchored is True


@pytest.mark.parametrize("text", ["x", "x/", "*.log"])
def test_a_pattern_without_another_slash_is_not_anchored(text):
    assert only(text).anchored is False


@pytest.mark.parametrize("text", ["**", "**/", "/**"])
def test_a_bare_double_star_compiles_to_one_any_depth_component(text):
    assert only(text).components == [None]


# ---------- 6. Wildcards and Git's wildmatch rules ----------

@pytest.mark.parametrize("text, hits, misses", [
    ("a*c", ["ac", "abc", "abbc"], ["ab", "a/c"]),
    ("a?c", ["abc"], ["ac", "abbc"]),
    ("[a-c]x", ["ax", "bx", "cx"], ["dx", "Ax"]),
    ("[!a]x", ["bx"], ["ax"]),
    ("[^a]x", ["bx"], ["ax"]),
    ("[]a]x", ["]x", "ax"], ["bx"]),
    ("[[:digit:]]x", ["0x", "9x"], ["ax", ":x"]),
    ("[[:alpha:][:digit:]]", ["a", "Z", "5"], ["-", "_"]),
    ("[a-c-e]", ["a", "b", "c", "-", "e"], ["d"]),
    ("[-a]", ["-", "a"], ["b"]),
    ("[a-]", ["-", "a"], ["b"]),
])
def test_wildcards(text, hits, misses):
    for name in hits:
        assert ignored(text + "\n", name), (text, name)
    for name in misses:
        assert not ignored(text + "\n", name), (text, name)


def test_an_unclosed_bracket_makes_the_whole_pattern_match_nothing():
    assert not ignored("foo[\n", "foo[")
    assert not ignored("foo[\n", "foo")
    assert not ignored("*[a\n", "x[a")
    assert not ignored("[[:alpha:]\n", "a")


def test_an_unknown_class_makes_the_pattern_match_nothing():
    assert not ignored("[[:nope:]]\n", "n")


def test_a_bracket_colon_without_its_closing_pair_is_a_member():
    assert ignored("[[:abc]\n", "[") and ignored("[[:abc]\n", "c")


def test_a_reversed_range_keeps_its_first_end_and_adds_nothing():
    assert ignored("[z-a]\n", "z")
    assert not ignored("[z-a]\n", "a")
    assert not ignored("[z-a]\n", "m")


def test_a_trailing_lone_backslash_makes_the_pattern_match_nothing():
    assert not ignored("bar\\\n", "bar")
    assert not ignored("bar\\\n", "bar\\")


@POSIX_ONLY
@pytest.mark.parametrize("text, name", [("\\*", "*"), ("\\?", "?"), ("\\[x]", "[x]"), ("\\\\", "\\"), ("a\\b", "ab")])
def test_escapes_outside_a_set(text, name):
    assert ignored(text + "\n", name)


def test_escaped_wildcards_do_not_act_as_wildcards():
    assert not ignored("\\*\n", "a") and not ignored("\\?\n", "a") and not ignored("\\[x]\n", "x")


def test_a_backslash_inside_a_set_escapes_the_next_character_as_git_does():
    # verified with git check-ignore (Git 2.54): [\a] is the set {a}; [a\]x has no closing ] and matches nothing;
    # [a\]x] holds a, ] and x; an escaped - is a member; an escaped range end is the character itself; [\\] is {\}
    assert ignored("[\\a]\n", "a") and not ignored("[\\a]\n", "\\")
    assert not any(ignored("[a\\]x\n", name) for name in ("ax", "a]x", "]", "x", "a"))
    assert ignored("[a\\]x]\n", "]") and ignored("[a\\]x]\n", "x") and not ignored("[a\\]x]\n", "ax")
    assert ignored("[a\\-z]y\n", "-y") and ignored("[a\\-z]y\n", "zy") and not ignored("[a\\-z]y\n", "by")
    assert ignored("[a-\\z]y\n", "by") and not ignored("[a-\\z]y\n", "\\y")
    assert ignored("[\\\\]\n", "\\") and not ignored("[\\\\]\n", "a")


# ---------- 7. ** as a whole component ----------

def test_double_star_inside_a_component_is_a_plain_star():
    assert ignored("a**b\n", "axxb") and not ignored("a**b\n", "a/x/b")
    assert ignored("**foo\n", "xfoo") and ignored("**foo\n", "d/xfoo")
    assert not ignored("a/**b\n", "a/x/b")


def test_runs_of_double_star_collapse_at_parse_time():
    collapsed = only("a/**/**/b").components
    assert len(collapsed) == 3 and collapsed[1] is None and collapsed[2] is not None
    assert len(only("a/**/**").components) == 2 and only("a/**/**").components[1] is None
    assert len(only("/".join(["**"] * 128) + "/x").components) == 2
    assert ignored("a/**/**/b\n", "a/b") and ignored("a/**/**/b\n", "a/x/y/b")
    assert ignored("a/**/**\n", "a/x") and not ignored("a/**/**\n", "a", is_dir=True)


# ---------- 8. Classification for the fast paths ----------

@pytest.mark.parametrize("text, kind, first", [
    ("*.suo", "suffix", None),
    ("Thumbs*", "prefix", None),
    ("[Dd]ebug*/", "glob", None),
    ("x*y", "glob", "x"),
    ("node_modules", "name", None),
    ("Generated\\ Files/", "name", None),
    ("/build", "path", None),
    ("doc/frotz", "path", None),
    ("a/*.c", "glob", "a"),
    ("**/x", "glob", None),
])
def test_classification(text, kind, first):
    pattern = only(text)
    assert pattern.kind == kind, (text, pattern.kind)
    if kind == "glob":
        assert pattern.first == first, (text, pattern.first)


def test_the_tables_hold_the_literal_texts():
    assert only("Generated\\ Files/").name == "Generated Files"
    assert only("/a/b/").path == "a/b"
    assert only("*.suo").suffix == ".suo"
    assert only("Thumbs*").prefix == "Thumbs"


# ---------- 9. Caps per ancestor chain ----------

def test_the_constants_equal_the_documented_numbers():
    assert gitignore.MAX_CHAIN_FILES == 32
    assert gitignore.MAX_PATTERNS == 2000
    assert gitignore.MAX_WILDCARD_CHARS == 8192
    assert gitignore.MAX_SET_TOKENS == 256
    assert gitignore.MAX_PATTERN_CHARS == 512
    assert gitignore.MAX_FILE_BYTES == 65536


def test_a_line_longer_than_the_limit_is_skipped_and_counted():
    parsed = parse_gitignore("a" * 513 + "\n" + "b" * 512 + "\nc\n")
    assert [p.name for p in parsed.patterns] == ["b" * 512, "c"]
    assert parsed.long_lines == 1
    assert not ignored("a" * 513 + "\n", "a" * 513)


def test_patterns_beyond_the_cap_along_a_chain_are_not_read():
    root = "".join(f"r{i}\n" for i in range(1500))
    nested = "".join(f"n{i}\n" for i in range(600))
    index = GitignoreIndex.from_texts({"": root, "d": nested, "e": nested})
    assert index.ignores_path("d/n499") and not index.ignores_path("d/n500")   # the 2,001st pattern of the chain
    assert index.ignores_path("e/n499") and not index.ignores_path("e/n500")
    assert index.ignores_path("r1499")
    assert any("2000 patterns" in text for text in index.limits_reached())


def test_the_files_beyond_the_cap_on_one_chain_are_not_read_while_a_sibling_chain_reads_its_own():
    deep = ["/".join(f"d{k}" for k in range(1, depth + 1)) for depth in range(1, 40)]
    texts = {"": "f0\n"}
    texts.update({path: f"f{path.count('/') + 1}\n" for path in deep})
    texts["side"] = "s\n"
    index = GitignoreIndex.from_texts(texts)
    bottom = deep[-1]
    assert index.ignores_path(bottom + "/f0") and index.ignores_path(bottom + "/f31")
    assert not index.ignores_path(bottom + "/f32") and not index.ignores_path(bottom + "/f33")
    assert index.ignores_path("side/s") and index.ignores_path("side/f0")
    assert any("32 .gitignore files" in text for text in index.limits_reached())


def test_wildcard_text_beyond_the_cap_along_a_chain_is_not_read():
    body = "*" + "x" * 98 + "*"                   # 100 characters of wildcard text each
    root = "".join(f"{body}{i:03d}\n" for i in range(81))        # 103 characters each: 8,343 in all
    index = GitignoreIndex.from_texts({"": root})
    admitted = 8192 // 103
    assert index.ignores_path("a" + "x" * 98 + f"b{admitted - 1:03d}")
    assert not index.ignores_path("a" + "x" * 98 + f"b{admitted:03d}")
    assert any("8 KB of wildcard patterns" in text for text in index.limits_reached())


def test_set_tokens_beyond_the_cap_along_a_chain_are_not_read():
    root = "".join("q" * 3 + "?" * 100 + f"{i}\n" for i in range(3))
    index = GitignoreIndex.from_texts({"": root})
    assert index.ignores_path("qqq" + "z" * 100 + "1")
    assert not index.ignores_path("qqq" + "z" * 100 + "2")
    assert any("256 ? and character-set tokens" in text for text in index.limits_reached())


def _only_set(text):
    """The single character set of a one-component pattern without *"""
    (token,) = [t for t in only(text).components[0].pieces[0] if not isinstance(t, str)]
    return token


def test_every_range_of_a_set_counts_toward_the_token_cap():
    # review of 3544dd3, H1: one set is one token however many ranges it holds no more
    assert only("x?\n").set_tokens == 1
    assert only("[ab]\n").set_tokens == 1
    assert only("[a-c]\n").set_tokens == 1
    assert only("[a-cx-z0-9_]\n").set_tokens == 3
    assert only("*[" + "b-b" * 165 + "]*x\n").set_tokens == 165
    assert only("[a-c][d-fg-i]?\n").set_tokens == 4
    # a range wider than 256 code points counts 8
    assert only("[\u0100-\u0201]\n").set_tokens == 8
    assert only("[\u0100-\u01ff]\n").set_tokens == 1
    assert only("[a-c\u0100-\u0300]\n").set_tokens == 9


def test_a_set_of_many_ranges_admits_only_what_the_token_cap_holds():
    line = "*[" + "b-b" * 165 + "]*x"
    index = GitignoreIndex.from_texts({"": f"{line}1\n{line}2\n"})
    assert index.ignores_path("abx1") and not index.ignores_path("abx2")
    assert any("256 ? and character-set tokens" in text for text in index.limits_reached())


def test_small_ranges_become_members_and_wide_ranges_stay_ranges():
    found = _only_set("[a-cx\\-z0-9]")
    assert found.ranges == () and found.chars == frozenset("abcx-z0123456789")
    wide = _only_set("[a-c\u0100-\u0300]")
    assert wide.chars == frozenset("abc\u0100") and wide.ranges == (("\u0100", "\u0300"),)
    negated = _only_set("[!a-c]")
    assert negated.negated and negated.chars == frozenset("abc") and negated.ranges == ()
    assert ignored("[a-c]x\n", "bx") and not ignored("[a-c]x\n", "dx") and ignored("[!a-c]x\n", "dx")
    assert ignored("[\u0100-\u0300]\n", "\u0200") and not ignored("[\u0100-\u0300]\n", "\u0301")


def test_literal_patterns_do_not_count_as_wildcard_text():
    root = "".join(f"{'x' * 400}{i}\n" for i in range(30))   # 12 KB of literal names
    index = GitignoreIndex.from_texts({"": root})
    assert index.ignores_path("x" * 400 + "29") and index.limits_reached() == []


def test_a_file_larger_than_the_limit_is_read_up_to_its_last_line_break(tmp_path):
    line = "p" * 99 + "\n"
    text = line * 656 + "last\n"
    assert len(text.encode()) > 65536
    (tmp_path / ".gitignore").write_text(text, encoding="utf-8")
    index = GitignoreIndex(tmp_path)
    assert index.ignores_path("p" * 99)
    assert not index.ignores_path("last")
    assert any(".gitignore files larger than 64 KB were read up to the limit: .gitignore" in t
               for t in index.limits_reached())


def test_a_file_of_exactly_the_limit_is_read_whole(tmp_path):
    text = ("p" * 99 + "\n") * 655 + "q" * 30 + "\nlast\n"
    assert len(text.encode()) == 65536
    (tmp_path / ".gitignore").write_text(text, encoding="utf-8")
    index = GitignoreIndex(tmp_path)
    assert index.ignores_path("last") and index.limits_reached() == []


# ---------- 10. Decoding ----------

def test_invalid_utf8_is_kept_and_matches_the_byte_identical_name():
    data = b"caf\xe9\n"
    name = os.fsdecode(b"caf\xe9") if sys.platform != "win32" else b"caf\xe9".decode("utf-8", "surrogateescape")
    assert GitignoreIndex.from_texts({"": data}).ignores_path(name)
    assert not GitignoreIndex.from_texts({"": data}).ignores_path("caf\u00e9")


@POSIX_ONLY
def test_invalid_utf8_matches_a_name_the_file_system_gives(tmp_path):
    try:
        (tmp_path / os.fsdecode(b"caf\xe9")).write_bytes(b"")
    except OSError:
        pytest.skip("this file system refuses names that are not UTF-8")
    (tmp_path / ".gitignore").write_bytes(b"caf\xe9\n")
    name = next(entry.name for entry in os.scandir(tmp_path) if entry.name.startswith("caf"))
    assert GitignoreIndex(tmp_path).ignores_entry("", name, False)


def test_a_bom_is_dropped():
    assert GitignoreIndex.from_texts({"": b"\xef\xbb\xbfx\n"}).ignores_path("x")
    assert GitignoreIndex.from_texts({"": "\ufeffx\n"}).ignores_path("x")


def test_an_empty_file_yields_nothing(tmp_path):
    (tmp_path / ".gitignore").write_bytes(b"")
    assert parse_gitignore("").patterns == [] and not GitignoreIndex(tmp_path).ignores_path("x")


# ---------- 11. Nothing raises ----------

def _debug_messages(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "headrace" and r.levelno == logging.DEBUG]


def test_a_directory_named_gitignore_counts_as_absent(tmp_path):
    (tmp_path / ".gitignore").mkdir()
    assert not GitignoreIndex(tmp_path).ignores_path("x")


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="FIFOs are POSIX-only")
def test_a_fifo_named_gitignore_counts_as_absent_and_does_not_block(tmp_path):
    os.mkfifo(tmp_path / ".gitignore")
    assert not GitignoreIndex(tmp_path).ignores_path("x")


@POSIX_ONLY
def test_a_symlinked_gitignore_is_not_read(tmp_path):
    (tmp_path / "real").write_text("x\n", encoding="utf-8")
    os.symlink(tmp_path / "real", tmp_path / ".gitignore")
    assert not GitignoreIndex(tmp_path).ignores_path("x")


@pytest.mark.skipif(sys.platform == "win32" or IS_ROOT, reason="file modes do not deny the owner here")
def test_an_unreadable_gitignore_counts_as_absent_and_is_logged_at_debug(tmp_path, caplog):
    caplog.set_level(logging.DEBUG, logger="headrace")
    (tmp_path / "sub").mkdir()
    target = tmp_path / "sub" / ".gitignore"
    target.write_text("x\n", encoding="utf-8")
    target.chmod(0)
    try:
        assert not GitignoreIndex(tmp_path).ignores_path("sub/x")
    finally:
        target.chmod(0o644)
    messages = [m for m in _debug_messages(caplog) if "sub/.gitignore" in m]
    assert messages and all(str(tmp_path) not in m for m in messages)
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING and "sub/.gitignore" in r.getMessage()]
