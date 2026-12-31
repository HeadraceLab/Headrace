"""Parse isolation fix (R4'): the total estimate of the dotted import names in a whole file is bounded by a
budget too.

- The single-name budget (1 MB) covers one name only: a file under 1 MB packed with 2500 distinct dotted
  imports (127 dots each), each estimated just under 1 MB, had every one parsed in this process, and on 3.13
  each such file still left about 133 MB behind for good (10 files: 225 -> 1418 MB).
- The pre-screen now accumulates, streaming, the estimates of every dotted import name in the whole file
  (without storing the names): when the total is at or above HEAVY_FILE_BUDGET (16 MB) the whole file is
  rejected outright, with a reason in the same style as the single-name rule
  ("... to take N MB of memory in total, not below the built-in budget of 16 MB"), transient=False.
  Unsampled short names count at the stride upper bound, so splitting into many short names does not get
  around it. The single-name 1 MB rule is unchanged and takes precedence.
- On 3.13 the worst-case retention from parsing one file in this process is measured at about 3.1 MB
  (non-ASCII) / 0.9 MB (ASCII). In real code the largest exact total for one file is about 70 KB, and the
  largest pre-screen upper bound about 485 KB.
"""
import os
import sysconfig
import time
import tracemalloc
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
from headrace import utils
from headrace.core import CoreChecker

_MB = 1024 * 1024
SRC_PACKAGE = Path(__file__).resolve().parents[1] / "src" / "headrace"


@pytest.fixture(autouse=True)
def fresh_isolation_state(monkeypatch):
    monkeypatch.setattr(iso, "_child_check", None)
    monkeypatch.setattr(iso, "_warned", set())
    for name in (iso.MODE_ENV, iso.MEMORY_ENV, iso.TIMEOUT_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")


@pytest.fixture
def no_child(monkeypatch):
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))


def _peak_increase(func):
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


def _fastest(func, repeat=3):
    best = float("inf")
    for _ in range(repeat):
        begin = time.perf_counter()
        func()
        best = min(best, time.perf_counter() - begin)
    return best


def _subbudget_file(tag, statements=2500):
    """The shape of the verifier's leak_subbudget.py: 127 dots per statement, each estimated at about 792 KB
    (below the single-name budget), all distinct; about 966 KB in total"""
    return "".join("import " + f"{tag}{j:04d}." + ".".join(["ab"] * 126) + ".c\n" for j in range(statements))


def _statement(letters, dots):
    """One import whose name has letters letters and dots dots in total, with segment lengths as even as
    possible (no exact division required)"""
    sizes = [letters // (dots + 1) + (1 if i < letters % (dots + 1) else 0) for i in range(dots + 1)]
    return "import " + ".".join("a" * n for n in sizes) + "\n"


# 8 dots, a 2047-character name (2048 with the space after the keyword): estimate 8 x 2048 x 16 = 256 KB; 64 of
# them add up to exactly 16 MB, with 128 KB of source
QUARTER_MB = _statement(2039, 8)
assert len(QUARTER_MB) == len("import ") + 2047 + 1


def _rejected_as_file(source):
    with pytest.raises(MemoryError, match="^code too complex: the names in the import statements are estimated, in the worst case, to take ") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value


# ---------- File total at or above the budget: the whole file is rejected outright ----------

@pytest.mark.parametrize("mode", ["suspicious", "all"])
def test_many_subbudget_names_are_rejected_as_a_file(monkeypatch, no_child, mode):
    monkeypatch.setenv(iso.MODE_ENV, mode)
    source = _subbudget_file("u000")
    assert len(source) < iso.ISOLATE_ABOVE_CHARS
    assert iso.looks_expensive(source) is True
    error, peak = _peak_increase(lambda: _rejected_as_file(source))
    verdict, heaviest, total = iso._measure_file(source)
    assert verdict == iso._NAME_HEAVY and heaviest < iso.HEAVY_NAME_BUDGET and total >= iso.HEAVY_FILE_BUDGET
    assert f"to take {total // _MB} MB of memory in total, not below the built-in budget of 16 MB" in str(error)
    assert "in the worst case" in str(error)                  # checkers rely on these words to recognise heavy_name
    assert error.transient is False
    assert peak < 8 * _MB, f"peak in this process {peak / _MB:.1f} MB"


@pytest.mark.parametrize("statements, rejected", [(64, True), (63, False)], ids=["exactly-16MB", "just-below"])
def test_file_budget_boundary(no_child, statements, rejected):
    """64 imports of 256 KB each add up to exactly 16 MB -> rejected; one fewer and the file is parsed in this
    process as usual (128 KB of source, no trial parse)"""
    source = QUARTER_MB * statements
    verdict, heaviest, total = iso._measure_file(source)
    assert heaviest < iso.HEAVY_NAME_BUDGET and total == statements * 256 * 1024     # each counts at the dots x length upper bound, exactly 256 KB
    if rejected:
        assert verdict == iso._NAME_HEAVY and iso.looks_expensive(source) is True
        assert _rejected_as_file(source).transient is False
    else:
        assert verdict == iso._NAME_OK and iso.looks_expensive(source) is False
        assert len(utils.parse_python_ast(source, "m.py").body) == statements


def test_unsampled_short_names_count_towards_the_total(no_child):
    """2000 names of 99 characters and 49 dots in one statement: name plus separator is only 101 characters and
    the sampling stride is 256, so about three fifths of the names are not checked one by one; they count
    toward the total at the stride x dots upper bound, so splitting into many short names does not get around
    it. The actual total is about 148 MB; counting only the sampled names (about 60 MB) would fall below the
    budget"""
    name = "a" + ".a" * 49
    source = "import " + ", ".join([name] * 2000) + "\n"
    exact = sum(49 * (len(name) + (1 if i == 0 else 0)) * 16 for i in range(2000))
    verdict, heaviest, total = iso._measure_file(source)
    assert heaviest < iso.HEAVY_NAME_BUDGET and exact <= total < 3 * exact, (exact, total)
    assert verdict == iso._NAME_HEAVY
    assert _rejected_as_file(source).transient is False


def test_single_name_rule_still_wins(no_child):
    """A single name that is itself at or above 1 MB: still rejected by the single-name rule (the reason gives
    that name's estimate), not by the total"""
    heavy = "import " + ".".join(["a" * 2000] * 64) + "\n"            # estimated at 123 MB
    source = heavy + QUARTER_MB * 100
    verdict, heaviest, total = iso._measure_file(source)
    assert verdict == iso._NAME_HEAVY and heaviest >= iso.HEAVY_NAME_BUDGET and total >= iso.HEAVY_FILE_BUDGET
    with pytest.raises(MemoryError, match="to take 123 MB of memory, not below the built-in budget of 1 MB") as info:
        utils.parse_python_ast(source, "z.py")
    assert "in total" not in str(info.value)


def test_end_to_end_is_a_parse_error(no_child, tmp_path):
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/s.py", _subbudget_file("u001"), {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert result.go_ahead is False and len(errors) == 1 and "of memory in total" in errors[0].message


def test_off_mode_is_untouched(monkeypatch, no_child):
    monkeypatch.setenv(iso.MODE_ENV, "off")
    assert len(utils.parse_python_ast(QUARTER_MB * 300, "m.py").body) == 300


def test_file_budget_constants():
    assert iso.HEAVY_FILE_BUDGET == 16 * _MB and iso.HEAVY_FILE_BUDGET >= 10 * iso.HEAVY_NAME_BUDGET


# ---------- Real code: totals far below the budget ----------

def _real_sources():
    for root in (Path(sysconfig.get_paths()["stdlib"]), SRC_PACKAGE):
        for dirpath, _, filenames in os.walk(root):
            for name in filenames:
                if name.endswith(".py"):
                    try:
                        yield Path(dirpath, name).read_bytes().decode("utf-8", "surrogateescape")
                    except OSError:
                        continue


def test_real_code_totals_stay_far_below_the_file_budget():
    """Every .py in the standard library plus this package's source: a file's total estimate stays under 1/10
    of the budget, never triggering"""
    sources = list(_real_sources())
    assert len(sources) > 500
    assert all(iso._scan_imports(source) == iso._NAME_OK for source in sources)
    biggest = max(iso._measure_file(source)[2] for source in sources)
    assert 0 < biggest <= iso.HEAVY_FILE_BUDGET // 10, f"largest total {biggest / _MB:.2f} MB"


# ---------- Linear, streaming ----------

@pytest.mark.parametrize("build", [
    lambda: _subbudget_file("u", 25000),                                          # 25,000 statements of 127 dots each
    lambda: "import " + ", ".join(["a" + ".a" * 127] * 40000) + "\n",             # 40,000 short names in one statement
    lambda: QUARTER_MB * 5000,                                                    # 5000 imports of 256 KB each
], ids=["many-statements", "many-short-names-one-statement", "many-quarter-mb"])
def test_file_total_scan_stays_linear_and_small(build):
    source = build()
    assert len(source) > 9 * _MB
    (verdict, _, total), peak = _peak_increase(lambda: iso._measure_file(source))
    assert verdict == iso._NAME_HEAVY and total >= iso.HEAVY_FILE_BUDGET
    assert peak < len(source) // 4, f"peak {peak / _MB:.1f} MB, source {len(source) / _MB:.1f} MB"
    assert _fastest(lambda: iso._measure_file(source)) < 2.0


# ---------- 3.13: checking many distinct files of this kind in a row does not accumulate resident memory ----------

@pytest.mark.skipif(iso._resident_bytes(os.getpid()) is None, reason="process resident memory is not available on this platform")
def test_checking_many_distinct_subbudget_files_does_not_accumulate(monkeypatch, tmp_path):
    """Batches of 6 distinct files (about 966 KB and 2500 imports each), 5 batches in a row; the batch with the
    smallest resident growth stays within 8 MB.
    Growth is measured before the verdicts are checked: without the file budget each file leaves about 133 MB
    behind on 3.13"""
    spawned = []
    real_popen = iso.subprocess.Popen

    def popen(*args, **kwargs):
        proc = real_popen(*args, **kwargs)
        if "lag:" in str(args[0]):
            spawned.append(proc)
        return proc
    monkeypatch.setattr(iso.subprocess, "Popen", popen)
    checker = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None)
    growth, results = [], []
    for batch in range(5):
        before = iso._resident_bytes(os.getpid())
        for i in range(6):
            results.append(checker.check_new_code(f"pkg/s{batch}_{i}.py", _subbudget_file(f"b{batch}f{i}"), {"files": []}))
        growth.append(iso._resident_bytes(os.getpid()) - before)
    assert min(growth) <= 8 * _MB, f"resident growth per batch of 6 files {[round(g / _MB, 1) for g in growth]} MB"
    assert all(r.go_ahead is False and [v for v in r.violations if v.type == "parse_error"] for r in results)
    assert spawned == []
