"""Review round 9, second follow-up (9c, parse isolation): the import-name pre-screen estimates memory, plus
cases with tabs inside names.

- The pre-screen used to count dots only, ignoring name length: a name under 1 MB with 255 dots and very long
  segments could make this process use 0.8-1.8 GB while parsing (parsing a dotted name creates a new string
  for every prefix, released only when parsing ends, so memory is about segments^2/2 x segment length x bytes
  per character; with a supplementary-plane character in the name the whole string is stored at 4 bytes per
  character, and NFKC expands one character into up to 4), and because there was no trial parse, a lower
  memory limit set by the user had no effect either. The streaming scan now also accumulates each name's
  character count and flags as suspicious any name whose worst-case estimate (dots x characters x bytes per
  character, with non-ASCII characters counted at the worst NFKC expansion) exceeds HEAVY_NAME_BUDGET, handing
  it to a trial parse in a subprocess (not rejected outright; the verdict follows the trial parse, with
  transient as usual). Import names in real code are only a few dozen characters long and never trigger it.
  The scan stays linear and streaming, with extra memory independent of the source size. (Since 9d: estimates
  at or above the memory limit are rejected outright, see test_review9_iso_9d_guard.py; since int-iso: every
  estimate at or above the 1 MB budget is rejected outright with transient=False, see
  test_review9_iso_int_reject.py.)
- A tab inside a name ('import a' + '.\\tb' * 300): a tab is inline whitespace, not a name boundary, so the
  name is still rejected.
"""
import ast
import os
import random
import re
import sysconfig
import tracemalloc
import uuid
from pathlib import Path

import pytest

from _timing import in_turn
from headrace import parse_isolation as iso
from headrace import prescreen
from headrace import utils

_MB = 1024 * 1024
SRC_PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def no_child(monkeypatch):
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))


@pytest.fixture
def spy_child(monkeypatch):
    """Records the trial parse subprocesses actually started"""
    started = []
    real_popen = iso.subprocess.Popen

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        if "lag:" in str(args[0]):
            started.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    return started


def _peak_increase(func):
    """Peak increase (bytes) in memory allocated by Python while func runs"""
    started = not tracemalloc.is_tracing()
    if started:
        tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        before = tracemalloc.get_traced_memory()[0]
        result = func()
        return result, tracemalloc.get_traced_memory()[1] - before
    finally:
        if started:
            tracemalloc.stop()


def _single_name_dots(source):
    """Uses ast to confirm that source is one import statement with a single name; returns its number of dots"""
    statement = ast.parse(source).body[0]
    if isinstance(statement, ast.ImportFrom):
        return statement.module.count(".") + statement.level
    assert len(statement.names) == 1
    return statement.names[0].name.count(".")


# The reviewer's three shapes: dots within the threshold (255 dots), very long segments
def _long_segments(kind, segment, dots=iso.DOTTED_SEGMENTS - 1):
    if kind == "ascii":                 # 1.05 MB; parsing in this process peaks at about 160 MB
        pieces = ["a" * segment] * (dots + 1)
    elif kind == "astral":              # a U+10000 in the first segment stores the whole name at 4 bytes per character: about 780 MB
        pieces = ["\U00010000" + "a" * segment] + ["a" * segment] * dots
    elif kind == "nfkc":                # segments of U+FDF7, which NFKC expands into 4 characters, 384 KB (UTF-8): about 520 MB
        pieces = ["\U00010000" + "ﷷ" * segment] + ["ﷷ" * segment] * dots
    else:
        raise ValueError(kind)
    return "import " + ".".join(pieces) + "\n"


VERIFIER_SHAPES = [("ascii", 4089), ("astral", 4089), ("nfkc", 500)]


def _estimate(name):
    """Recomputes the estimate in the test as documented: dots x (1 per ASCII character, the worst expansion
    factor per non-ASCII character) x bytes per character"""
    wide = sum(c >= "\x80" for c in name)
    return name.count(".") * (len(name) - wide + wide * iso._NFKC_EXPANSION) * iso._BYTES_PER_CHAR


# ---------- Names with very long segments: flagged as suspicious by the memory estimate, handed to trial parse ----------

@pytest.mark.parametrize("kind, segment", VERIFIER_SHAPES, ids=[k for k, _ in VERIFIER_SHAPES])
def test_long_segments_are_heavy_not_long(kind, segment):
    """The dots stay below the threshold: the verdict comes from the estimate, not the segment count (a
    pre-screen-level result; guard rejects overly heavy names outright too).
    The 1 MB samples are not parsed in this process (a single parse on 3.13 leaves 120-520 MB behind for good):
    the dots are counted directly, and "it is a single name" is confirmed with ast on a scaled-down version of
    the same shape with 2-character segments"""
    source = _long_segments(kind, segment)
    assert len(source) < iso.ISOLATE_ABOVE_CHARS and source[len("import "):-1].count(".") == iso.DOTTED_SEGMENTS - 1
    assert _single_name_dots(_long_segments(kind, 2)) == iso.DOTTED_SEGMENTS - 1
    assert iso.looks_expensive(source) is True
    assert iso._has_long_import(source) is False                  # dots below the threshold: not a definitive rejection
    assert iso._scan_imports(source) == iso._NAME_HEAVY
    assert _estimate(source[7:-1]) >= iso.HEAVY_NAME_BUDGET


@pytest.mark.parametrize("kind, segment, limit_mb", [("ascii", 4089, "1"), ("astral", 4089, "128"), ("nfkc", 500, "64")],
                         ids=["ascii", "astral", "nfkc"])
def test_heavy_import_is_rejected_whatever_the_limit(monkeypatch, spy_child, kind, segment, limit_mb):
    """Default level: this process no longer parses, and the peak stays far below the former hundreds of MB.
    In 9c the trial parse subprocess was killed by the limit; since 9d an estimate at or above the limit is
    rejected outright without a subprocess; since int-iso everything at or above the budget is rejected
    outright (a definitive result), and when the estimate is also at or above the limit the reason adds a
    note"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, limit_mb)
    source = _long_segments(kind, segment)

    def parse():
        with pytest.raises(MemoryError, match=f"not below the built-in budget of 1 MB, also not below the memory limit of {limit_mb} MB") as info:
            utils.parse_python_ast(source, "z.py")
        return info.value
    error, peak = _peak_increase(parse)
    assert error.transient is False
    assert spy_child == []
    assert peak < 8 * _MB, f"peak in this process {peak / _MB:.1f} MB"


def test_heavy_import_below_the_limit_is_rejected_too(monkeypatch, spy_child):
    """An estimate over the budget but below the memory limit: in 9c it was trial-parsed first and, once the
    child succeeded, parsed in this process as usual; since int-iso it is rejected outright as well (after
    the child "succeeds" this process has to parse again anyway, and from 3.13 the name is also interned for
    good), and the reason does not mention the limit"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    source = "import " + ".".join(["a" * 2000] * 64) + "\n"        # 63 dots, 120,000 characters: estimated at 123 MB, actually about 5 MB
    assert iso._scan_imports(source) == iso._NAME_HEAVY
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB$") as info:
        utils.parse_python_ast(source, "m.py")
    assert info.value.transient is False and spy_child == []


def test_heavy_import_end_to_end_is_a_parse_error_with_a_low_limit(monkeypatch, tmp_path):
    """The reviewer's end-to-end reproduction: check_new_code, a 128 MB memory limit and a 1 MB import whose
    first character is U+10000; it used to get go_ahead while this process used 780 MB"""
    from headrace.core import CoreChecker
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "128")
    source = _long_segments("astral", 4089)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/evil.py", source, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "code too complex" in errors[0].message and "128 MB" in errors[0].message


def test_off_mode_still_parses_long_segments_in_process(monkeypatch):
    monkeypatch.setenv(iso.MODE_ENV, "off")
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("off must not start a subprocess"))
    assert utils.parse_python_ast(_long_segments("ascii", 6), "m.py").body     # estimated at 7 MB: keeps what 3.13 interns when parsing in this process small


# ---------- The estimate is an upper bound on actual memory (parsed in this process, measured with tracemalloc) ----------

def _fresh(source):
    """Prefixes the first segment with a marker never seen in this process, so every prefix of the name is a new
    string.
    The 3.13 parser interns the identifiers it parses (including every prefix of a dotted name) for good, so
    parsing a name this process has parsed before allocates almost nothing (measured with a name of 33 segments
    x 2000 characters: after the tree is freed 3.13 still holds about 1 MB, 3.10-3.12 hold 0); if an earlier
    test had parsed the same name, the peak measured here would shrink to a few percent of the real one. The
    estimate is about the first parse, so it is measured on a new name"""
    return source.replace("import ", "import u" + uuid.uuid4().hex, 1)


# Estimate / measured peak on a new name (measured on 3.10-3.13): about 25-31x for pure ASCII, about 5-8x with
# non-ASCII characters in the name. The 64x upper bound leaves about 2x headroom; it only guards against a
# wildly off estimate (one that far off would trigger on real code too), and is not product behaviour
ESTIMATE_OVER_PEAK_MAX = 64


# Every name's estimate stays within 8 MB: "estimate >= measured" does not depend on size, while 3.13 interns
# names parsed in this process for good, so measuring names with multi-GB estimates would push the pytest
# main process to 1.8 GB (a 2 GiB container gets killed)
@pytest.mark.parametrize("kind, segment, dots", [
    ("ascii", 450, 32), ("ascii", 6, 255), ("astral", 450, 32), ("astral", 6, 255),
    ("nfkc", 110, 32), ("nfkc", 1, 255),
], ids=["ascii-32", "ascii-255", "astral-32", "astral-255", "nfkc-32", "nfkc-255"])
def test_estimate_bounds_the_real_parser_memory(kind, segment, dots):
    ast.parse(_long_segments(kind, segment, dots))      # simulate an earlier test having parsed the same name: must not affect the result
    source = _fresh(_long_segments(kind, segment, dots))
    _, peak = _peak_increase(lambda: ast.parse(source))
    estimate = _estimate(source[7:-1])
    assert estimate >= peak, f"estimate {estimate / _MB:.1f} MB < measured {peak / _MB:.1f} MB"
    assert estimate <= ESTIMATE_OVER_PEAK_MAX * peak, "the estimate must not be too far off (or real code would trigger too)"


def test_budget_and_factors_are_conservative():
    assert iso.HEAVY_NAME_BUDGET == _MB                # from 3.13 names parsed in this process are interned for good, see test_review9_iso_313_retention.py
    assert iso._NFKC_EXPANSION >= 4             # NFKC expands a character allowed in identifiers into at most 4 (U+FDF2-U+FDF8 and others)
    assert iso._BYTES_PER_CHAR >= 8             # 4 bytes of storage plus at most 4 bytes of UTF-8 cache


def test_nfkc_expansion_matches_the_unicode_data():
    """Recomputes the expansion factor from the current interpreter's Unicode data: the parser applies NFKC to
    non-ASCII identifiers, so how many characters can one identifier character expand into at most"""
    import unicodedata
    expansion = max(len(unicodedata.normalize("NFKC", c)) for c in map(chr, range(0x80, 0x110000))
                    if ("a" + c).isidentifier())
    assert expansion == iso._NFKC_EXPANSION


# ---------- Real code never triggers ----------

def _real_sources():
    roots = [Path(sysconfig.get_paths()["stdlib"]), SRC_PACKAGE]
    for root in roots:
        for dirpath, _, filenames in os.walk(root):
            for name in filenames:
                if name.endswith(".py"):
                    try:
                        yield Path(dirpath, name).read_bytes().decode("utf-8", "surrogateescape")
                    except OSError:
                        continue


def test_real_code_never_looks_heavy(monkeypatch):
    """Every .py in the standard library plus this package's source: no import name is too long or too heavy;
    even a budget 16 times smaller never triggers"""
    sources = list(_real_sources())
    assert len(sources) > 500
    assert all(iso._scan_imports(source) == iso._NAME_OK for source in sources)
    monkeypatch.setattr(prescreen, "HEAVY_NAME_BUDGET", iso.HEAVY_NAME_BUDGET // 16)
    assert all(iso._scan_imports(source) == iso._NAME_OK for source in sources)


@pytest.mark.parametrize("source", [
    "import os.path, sys\nfrom a.b.c import (d, e as f)\n" * 2000,
    "import " + ", ".join(f"pkg.sub{i}.mod{i} as m{i}" for i in range(1000)) + "\n",        # one 23,000-character import (unsampled short names count at the 256-character upper bound; it takes over two thousand dotted short names to reach the 16 MB file budget)
    "from pkg import (" + ", ".join(f"name{i}" for i in range(20000)) + ")\n",
    "import " + ".".join(["segment"] * 50) + "\n",                                             # 50 segments, 400 characters: estimated at 320 KB
    # CJK fixture: non-ASCII (CJK) module, name and alias spellings must not count as heavy imports
    "from 包.模块.子模块 import 名字 as 别名\n" * 2000,
    "import " + ".".join(["名字"] * 50) + "\n",                                                 # estimated at 360 KB
], ids=["ordinary", "many-as-one-statement", "huge-from-list", "50-segments", "non-ascii", "non-ascii-50-segments"])
def test_ordinary_shapes_are_not_heavy(no_child, source):
    assert iso._scan_imports(source) == iso._NAME_OK
    assert utils.parse_python_ast(source, "m.py").body


# ---------- Linear, streaming, extra memory independent of the source size ----------

def _heavy_adversarial_inputs(unit=10 * _MB):
    below = ".".join(["a" * 38] * 41)                       # 40 dots, 1598 characters: estimated at 1022720 B, just under the 1 MB budget
    # "file": no single name reaches the 1 MB budget, but the estimates of the hundreds of thousands of dotted
    # names in a whole 10 MB import statement add up (actually 120 MB-6.7 GB) to at least the 16 MB file budget
    # (since R4'), so the whole file is rejected
    return [
        ("many-short-dotted", "import " + "a.b," * (unit // 4) + "c\n", "file"),
        ("stride-sized-names", "import " + ("a" * 254 + ".,") * (unit // 256) + "c\n", "file"),
        ("one-name-long", "import a" + ("." + "b" * 1000) * (unit // 1001) + "\n", "long"),
        ("one-name-heavy", "import " + ".".join(["a" * 100000] * 101) + "\n", "heavy"),
        ("non-ascii-short", "import " + "á.," * (unit // 3) + "c\n", "file"),
        ("non-ascii-wide-names", "import " + ("é" * 2000 + ".,") * (unit // 2002) + "c\n", "file"),
        ("just-below-budget", "import " + (below + ",") * (unit // len(below)) + "c\n", "file"),
        ("heavy-after-many", "import " + "a.b," * (unit // 4) + ".".join(["a" * 100000] * 101) + "\n", "heavy"),
    ]


@pytest.mark.parametrize("name, source, expected", _heavy_adversarial_inputs(),
                         ids=[name for name, _, _ in _heavy_adversarial_inputs()])
def test_memory_rule_stays_linear_and_small_on_adversarial_input(name, source, expected):
    """The scan of each input of about 10 MB takes at most 8 times that of the same shape at a quarter of the size
    (the fastest of five runs through tests/_timing.py, taken in turn, the baseline counted as at least 100 ms)
    (AZL-41: in place of an absolute bound, which a matrix lane's load comes within a factor of three of)"""
    assert len(source) > 9 * _MB
    (found, heaviest, total), peak = _peak_increase(lambda: iso._measure_file(source))
    assert found == {"file": iso._NAME_HEAVY, "heavy": iso._NAME_HEAVY, "long": iso._NAME_LONG}[expected]
    if expected == "file":
        assert heaviest < iso.HEAVY_NAME_BUDGET and total >= iso.HEAVY_FILE_BUDGET
    elif expected == "heavy":
        assert heaviest >= iso.HEAVY_NAME_BUDGET
    assert peak < len(source) // 4, f"peak {peak / _MB:.1f} MB, source {len(source) / _MB:.1f} MB"
    quarter = {n: s for n, s, _ in _heavy_adversarial_inputs(10 * _MB // 4)}[name]
    took_quarter, took_whole = in_turn(lambda: iso._scan_imports(quarter), lambda: iso._scan_imports(source))
    assert took_whole < 8 * max(took_quarter, 0.1), (took_quarter, took_whole)


def _reference_scan(text, threshold, budget):
    """Reference: split at , ( ) and count dots, characters and non-ASCII characters name by name"""
    verdict = iso._NAME_OK
    for piece in re.split(r"[,()]", text):
        dots = piece.count(".")
        wide = sum(c >= "\x80" for c in piece)
        if dots >= threshold:
            return iso._NAME_LONG
        if dots * (len(piece) - wide + wide * iso._NFKC_EXPANSION) * iso._BYTES_PER_CHAR >= budget:
            verdict = iso._NAME_HEAVY
    return verdict


@pytest.mark.parametrize("chunk", [1, 2, 3, 5, 8, 64, 64 * 1024])
def test_streaming_scan_matches_splitting(monkeypatch, chunk):
    """The chunked, sampling streaming scan agrees case by case with the three-way verdict of "split, then
    count" (with tiny chunks a name spans many chunks; the threshold and budget are lowered so that random
    input often reaches them)"""
    rng = random.Random(chunk)
    alphabet = ["."] * 6 + [",", "(", ")", "a", "b", "?", " ", "\\", "\n", "·", "́", "é", "\U0001f600",
                            "\ud800", "ﷷ", "#", ";"]
    monkeypatch.setattr(prescreen, "_SCAN_CHUNK", chunk)
    for _ in range(3000):
        threshold = rng.randint(1, 7)
        budget = rng.randint(1, 4000)
        monkeypatch.setattr(prescreen, "DOTTED_SEGMENTS", threshold)
        monkeypatch.setattr(prescreen, "HEAVY_NAME_BUDGET", budget)
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 48)))
        start = rng.randint(0, len(text))
        end = rng.randint(start, len(text))
        expected = _reference_scan(text[start:end], threshold, budget)
        assert iso._scan_names(text, start, end) == expected, (ascii(text), start, end, threshold, budget)


def test_long_name_wins_over_heavy_name(no_child):
    """A file with both an overly heavy name and an overly long name: the definitive rejection wins, with no
    subprocess.
    The source must stay within the 3.10 size limit (SAFE_PARSE_MAX_CHARS), otherwise it is first
    rejected with "source exceeds" and the precedence between the two cannot be observed"""
    heavy = "import " + ".".join(["a" * 30000] * 101) + "\n"        # 100 dots, 3.03 million characters: estimated at about 4.8 GB
    source = heavy + "import a" + ".b" * 300 + "\n"
    assert len(source) <= utils.SAFE_PARSE_MAX_CHARS
    assert iso._scan_imports(heavy) == iso._NAME_HEAVY
    assert iso._scan_imports(source) == iso._NAME_LONG
    with pytest.raises(MemoryError, match="import statement") as info:
        utils.parse_python_ast(source, "z.py")
    assert info.value.transient is False


# ---------- Tabs inside names ----------

@pytest.mark.parametrize("source", [
    "import a" + ".\tb" * 300 + "\n",
    "import a" + "\t.b" * 300 + "\n",
    "import " + ".\t".join(["a"] * 300) + " as c\n",
    "from a" + ".\tb" * 300 + " import c\n",
], ids=["dot-tab", "tab-dot", "many-tabs-as", "from"])
def test_tab_inside_a_name_is_not_a_separator(no_child, source):
    """A tab is inline whitespace: ast treats these as a single name, so the pre-screen must not split the name
    at the tab either (otherwise no piece would reach the threshold)"""
    assert _single_name_dots(source) >= iso.DOTTED_SEGMENTS
    assert iso.looks_expensive(source) is True
    with pytest.raises(MemoryError, match="import statement") as info:
        utils.parse_python_ast(source, "z.py")
    assert info.value.transient is False
