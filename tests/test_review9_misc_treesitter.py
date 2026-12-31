"""Review round 9 integration fix: with tree-sitter installed, source files over the size limit are not handed to it
but go straight to the regex path.

The per-language grammars of the optional tree-sitter dependency are themselves quadratic: a long run of crafted
tokens (for example ?$- repeated in PHP, ?&! repeated in C# with tree-sitter-c-sharp 0.23.5, a<>:: repeated in C++)
takes 0.5–2 seconds at 4 KB, 2–6 seconds at 8 KB, and tens of seconds to minutes at 256 KB; tree-sitter-c-sharp
0.24.0 reads repeated ?&! in linear time, still over a second at 256 KB. Newer py-tree-sitter versions dropped
Parser.timeout_micros, and any exception in the progress callback makes the interpreter segfault, so there is no
in-process time limit. Files are parsed in the worker process (ts_worker) under a time limit
(HEADRACE_TREE_SITTER_TIMEOUT, default 2 seconds), which is why the size limit HEADRACE_TREE_SITTER_MAX_KB can default
to 256 KB; files over it once encoded as UTF-8 skip tree-sitter, with results exactly the same as the regex path
without tree-sitter installed (the regex path is already linear), and a file the worker cannot parse within the
time limit takes the regex path too, with a warning on its entry.
"""
import time

import pytest

from headrace import scanner as scanner_module
from headrace.scanner import ProjectScanner
from headrace.tree_sitter_parser import FAILURE_WARNINGS, TIMED_OUT, TSFileResult, too_large_warning

ENV = "HEADRACE_TREE_SITTER_MAX_KB"


@pytest.fixture(autouse=True)
def _no_configured_limit(monkeypatch):
    monkeypatch.delenv(ENV, raising=False)


class _RecordingTreeSitter:
    """Records the files it is asked to parse and reports a function named from_tree_sitter, so the path taken can
    be told apart"""

    def __init__(self):
        self.parsed = []

    def is_available(self):
        return True

    def supports_file(self, path):
        return True

    def parse_file(self, path, content):
        self.parsed.append(path)
        return TSFileResult(path=path, language="go", functions=[{"name": "run", "line": 3, "length": 3},
                                                                 {"name": "from_tree_sitter", "line": 1, "length": 3}])


def _scanner(root, language, fake=None):
    scanner = ProjectScanner(root, language, gitignore=None)
    if fake is not None:
        scanner._ts_parser, scanner._use_tree_sitter = fake, True
    else:
        scanner._use_tree_sitter = False
    return scanner


# ---------- reading the limit ----------

DEFAULT = 256 * 1024


@pytest.mark.parametrize("raw, expected", [(None, DEFAULT), ("", DEFAULT), ("abc", DEFAULT), ("0", DEFAULT), ("-3", DEFAULT),
                                           ("nan", DEFAULT), ("64", 65536), ("0.5", 512), (" 16 ", 16384)])
def test_limit_from_environment(monkeypatch, raw, expected):
    if raw is not None:
        monkeypatch.setenv(ENV, raw)
    assert scanner_module.tree_sitter_max_bytes() == expected


@pytest.mark.parametrize("raw", ["1e308", "1.7976931348623157e308", "1e30"])
def test_a_huge_limit_reads_as_no_practical_limit(monkeypatch, raw):
    """A finite value whose size in bytes is too large to be an integer is capped instead of raising"""
    monkeypatch.setenv(ENV, raw)
    limit = scanner_module.tree_sitter_max_bytes()
    assert isinstance(limit, int) and limit >= 2 ** 62



@pytest.mark.parametrize("raw", ["1e30", "1e308", "1e309", "inf"])
def test_a_huge_limit_is_capped_at_the_largest_size_limit(monkeypatch, raw):
    """1e30 KB is a finite number of bytes, 1e308 KB is not, and 1e309 and inf are infinite as KB already; all read
    as MAX_TREE_SITTER_BYTES"""
    from headrace.tree_sitter_parser import MAX_TREE_SITTER_BYTES
    monkeypatch.setenv(ENV, raw)
    assert scanner_module.tree_sitter_max_bytes() == MAX_TREE_SITTER_BYTES

def test_a_scan_with_a_huge_limit_hands_files_to_tree_sitter(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, "1e308")
    (tmp_path / "large.go").write_text(_go_file(64 * 1024), encoding="utf-8")
    fake = _RecordingTreeSitter()
    _scanner(tmp_path, "go", fake).scan()
    assert fake.parsed == ["large.go"]


# ---------- over the limit: the regex path ----------

# Since the C++ milestone no language takes its symbols from tree-sitter (the generic branch is gone): the limit is
# shown on a Go file, whose function lengths tree-sitter measures (_measure)
def _go_file(size):
    body = "package p\n\nfunc run() int { return 0 }\n"
    return body + "/" * (size - len(body) - 1) + "\n"   # pad with a comment to exactly size bytes


def test_files_above_the_limit_skip_tree_sitter(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV, "1")
    (tmp_path / "small.go").write_text(_go_file(1024), encoding="utf-8")
    (tmp_path / "large.go").write_text(_go_file(1025), encoding="utf-8")
    fake = _RecordingTreeSitter()
    result = _scanner(tmp_path, "go", fake).scan()
    assert fake.parsed == ["small.go"]
    files = {entry["path"]: entry for entry in result["files"]}
    assert files["small.go"]["function_lines"] == {"run": 3}
    assert files["large.go"]["function_lines"] == {"run": 0}
    regex_only = {entry["path"]: entry for entry in _scanner(tmp_path, "go").scan()["files"]}
    # The entry is the regex path's, with the warning of the size limit (queue row AZL-23)
    large = dict(files["large.go"])
    assert large.pop("warning") == too_large_warning("go", True)
    assert large == regex_only["large.go"]


def test_limit_counts_utf8_bytes(tmp_path, monkeypatch):
    """The limit counts UTF-8 bytes: 600 é's are only 600 characters but 1200 bytes"""
    monkeypatch.setenv(ENV, "1")
    (tmp_path / "wide.go").write_text("package p\n\nfunc run() int { return 0 }\n// " + "é" * 600 + "\n",
                                      encoding="utf-8")
    fake = _RecordingTreeSitter()
    _scanner(tmp_path, "go", fake).scan()
    assert fake.parsed == []


def test_javascript_function_lengths_follow_the_limit(tmp_path, monkeypatch):
    """JS/TS names have always come from the regexes, and tree-sitter only adds function line counts: over the limit,
    the line count is recorded as 0, the same as without tree-sitter installed"""
    monkeypatch.setenv(ENV, "1")
    code = "function from_tree_sitter() {\n  return 1;\n}\n"
    (tmp_path / "small.js").write_text(code, encoding="utf-8")
    (tmp_path / "large.js").write_text(code + "//" + "x" * 1100 + "\n", encoding="utf-8")
    fake = _RecordingTreeSitter()
    files = {entry["path"]: entry for entry in _scanner(tmp_path, "javascript", fake).scan()["files"]}
    assert fake.parsed == ["small.js"]
    assert files["small.js"]["function_lines"] == {"from_tree_sitter": 3}
    assert files["large.js"]["function_lines"] == {"from_tree_sitter": 0}


# ---------- real timings with tree-sitter installed ----------

GRAMMARS = {"php": "php", "csharp": "c_sharp", "cpp": "cpp", "go": "go", "rust": "rust", "java": "java"}


def _real_scanner(root, language):
    pytest.importorskip("tree_sitter")
    scanner = ProjectScanner(root, language, gitignore=None)
    if not scanner._use_tree_sitter or GRAMMARS[language] not in scanner._ts_parser.get_supported_languages():
        pytest.skip(f"no tree-sitter grammar for {language}")
    return scanner


def _timed_scan(root, language):
    started = time.perf_counter()
    result = _real_scanner(root, language).scan()
    return time.perf_counter() - started, result


# The worst repeated shapes for each grammar (0.4–2 seconds already at 4 KB, quadratic), plus the R6 ones of the full
# verification report (the C++ shapes of the generic tree-sitter branch left with it in the C++ milestone; the C++
# wiring of the function lengths brought its own: repeated ?&! takes about 0.55 seconds at 4 KB in the worker)
SLOW_FOR_TREE_SITTER = [
    # A Go, Java, Kotlin, Rust, PHP or C# file is handed to tree-sitter only when the regex rules find a function to
    # measure
    # C#: tree-sitter-c-sharp 0.23.5 is quadratic on repeated ?&! (about 1.5 seconds at 4 KB); version 0.24.0 reads it
    # as an error tree in linear time, about 1.8 seconds at 256 KB and milliseconds at 16 KB, so the file is as large
    # as the limit lets it be, where every installed version of the grammar is slower than the time limit
    pytest.param("csharp", "A.cs", "class A {\n    void F() {\n", "?&!", (1 << 18) - 64, id="csharp"),
    pytest.param("php", "a.php", "<?php function f() {\n", "?$-", 1 << 14, id="php"),
    pytest.param("go", "a.go", "package p\n\nfunc F() {\n", "1!-", 1 << 14, id="go"),
    pytest.param("rust", "a.rs", "fn f() {\n", "&!=", 1 << 14, id="rust"),
    pytest.param("java", "A.java", "class A {\n    void f() {\n", "!~)", 1 << 14, id="java"),
    pytest.param("cpp", "a.cc", "void f() {\n", "?&!", 1 << 14, id="cpp"),
    # The head keeps the file within the 256 KB limit
    pytest.param("csharp", "B.cs", "class B {\n    void F() {\n", "a<>::", (1 << 18) - 64, id="csharp-r6"),
    pytest.param("java", "B.java", "", "import ", 1 << 20, id="java-r6"),
]

# A crafted C# file within the default size limit that every installed version of the C# grammar takes longer than
# the time limits of these tests to read (see the csharp case above). Where the grammar is linear on it, the margin is
# the machine's speed: about 1.7 seconds on the reference machine against the limit of 0.5 seconds, the same margin
# the csharp-r6 case has always had; a test that fails here with "could not read" in place of "timed out" ran on a
# machine over three times as fast
CRAFTED_CSHARP = "class A {\n    void F() {\n" + "?&!" * (((1 << 18) - 64) // 3) + "\n"


@pytest.mark.parametrize("language, name, head, unit, size", SLOW_FOR_TREE_SITTER)
def test_slow_shapes_fall_back_to_regex(tmp_path, monkeypatch, language, name, head, unit, size):
    """Under the default limits these files take the regex path, with the same result as without tree-sitter
    installed: a file within 256 KB is handed to the worker process and cut off at the time limit (0.5 seconds here,
    so the test stays fast), a larger one skips tree-sitter outright"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_TIMEOUT", "0.5")
    (tmp_path / name).write_text(head + unit * (size // len(unit)) + "\n", encoding="utf-8")
    took, with_ts = _timed_scan(tmp_path, language)
    assert took < 3.0, f"{took:.1f}s"
    entry = with_ts["files"][0]
    if size <= DEFAULT:
        assert "timed out" in entry.pop("warning")
        assert with_ts.pop("warnings") == [f"{name}: {FAILURE_WARNINGS[TIMED_OUT]}"]
        with_ts["warnings"] = []
    else:
        assert "warning" not in entry
    assert with_ts == _scanner(tmp_path, language).scan()


def test_files_within_the_limit_still_use_tree_sitter(tmp_path):
    scanner = _real_scanner(tmp_path, "go")
    (tmp_path / "box.go").write_text("package box\n\nfunc Size() int {\n\treturn 1\n}\n", encoding="utf-8")
    calls = []
    original = scanner._ts_parser.parse_file

    def recording(path, content):
        calls.append(path)
        return original(path, content)
    scanner._ts_parser.parse_file = recording
    try:
        entry = scanner.scan()["files"][0]
    finally:
        del scanner._ts_parser.parse_file  # the class's method again (assigning the bound method back would stay)
    assert calls == ["box.go"] and entry["functions"] == ["Size"] and entry["function_lines"] == {"Size": 3}
    # The process's parser is shared: no stand-in of this test stays on it, so a later test's stand-in on the class
    # (tests/test_js_tsx_reparse_failure.py) is the one the parser uses
    assert "parse_file" not in vars(scanner._ts_parser)


def test_raising_the_limit_lets_tree_sitter_parse_again(tmp_path, monkeypatch):
    """The limit decides whether a file is handed to tree-sitter at all: at 4 KB, a crafted C# file of almost 256 KB
    takes the regex path at once; at 256 KB it is handed to the worker process, which spends the time limit on it (0.5
    seconds here; every installed version of the C# grammar takes over a second on it) before the file takes the
    regex path"""
    monkeypatch.setenv("HEADRACE_TREE_SITTER_TIMEOUT", "0.5")
    (tmp_path / "A.cs").write_text(CRAFTED_CSHARP, encoding="utf-8")
    monkeypatch.setenv(ENV, "4")
    fast, skipped = _timed_scan(tmp_path, "csharp")
    monkeypatch.setenv(ENV, "256")
    slow, cut_off = _timed_scan(tmp_path, "csharp")
    assert fast < 0.3 and 0.5 <= slow < 2.0, (fast, slow)
    # Over the limit the entry carries the warning of the size limit (queue row AZL-23), not a timeout
    assert skipped["files"][0]["warning"] == too_large_warning("csharp", True)
    assert "timed out" in cut_off["files"][0]["warning"]
