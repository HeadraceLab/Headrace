"""Integration fix (int-iso): every import name whose estimate is at or above the budget is rejected outright,
with no trial parse any more.

- After e382500 lowered the budget to 1 MB, names over the budget were first trial-parsed in a subprocess; once
  the child succeeded, this process still had to parse again to get the syntax tree, so the permanent
  interning on 3.13 happened anyway (the verifier's reproduction: 4 crafted files, 144 -> 463 MB). Every name
  whose estimate is at or above the budget (1 MB) is now rejected outright: the verdict depends only on the
  constant budget, not on machine state, so transient=False (a definitive result that may be cached); the
  reason states the estimate and the budget, and adds a note when the estimate is also at or above the memory
  limit (the recommendation categories rely on these words). The off level is unchanged, and real code still
  never triggers (largest estimate 5.6 KB).
- On 3.13, checking N distinct files of this kind in a row keeps resident memory growth bounded (minimum of 5
  runs).
"""
import os
import tracemalloc

import pytest

from headrace import parse_isolation as iso
from headrace import utils
from headrace.core import CoreChecker

_MB = 1024 * 1024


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


def _long_segments(kind, segment, dots=iso.DOTTED_SEGMENTS - 1):
    if kind == "ascii":
        pieces = ["a" * segment] * (dots + 1)
    elif kind == "astral":
        pieces = ["\U00010000" + "a" * segment] + ["a" * segment] * dots
    else:
        pieces = ["\U00010000" + "ﷷ" * segment] + ["ﷷ" * segment] * dots
    return "import " + ".".join(pieces) + "\n"


SHAPES = {
    "verifier-ascii-4 GB": _long_segments("ascii", 4089),
    "verifier-astral-4 GB": _long_segments("astral", 4089),
    "verifier-nfkc-2 GB": _long_segments("nfkc", 500),
    "modest-123 MB": "import " + ".".join(["a" * 2000] * 64) + "\n",
    "dot-threshold-2 MB": "import a" + ".b" * 255 + "\n",
    "at-budget-1 MB": "import " + "a" * 32767 + "." + "a" * 32767 + "\n",
}


def _rejected(source):
    with pytest.raises(MemoryError, match="^code too complex: the name in the import statement is estimated, in the worst case, to take ") as info:
        utils.parse_python_ast(source, "z.py")
    return info.value


# ---------- Estimate at or above the budget: rejected outright, no subprocess, a definitive result ----------

@pytest.mark.parametrize("mode", ["suspicious", "all"])
@pytest.mark.parametrize("name", list(SHAPES), ids=list(SHAPES))
def test_heavy_name_is_rejected_without_a_child(monkeypatch, no_child, mode, name):
    monkeypatch.setenv(iso.MODE_ENV, mode)
    source = SHAPES[name]
    verdict, estimate = iso._measure_imports(source)
    assert verdict == iso._NAME_HEAVY and estimate >= iso.HEAVY_NAME_BUDGET == _MB
    error, peak = _peak_increase(lambda: _rejected(source))
    assert f"to take {estimate // _MB} MB of memory, not below the built-in budget of 1 MB" in str(error)
    assert error.transient is False                       # depends only on the constant budget: a definitive result that may be cached
    assert peak < 8 * _MB, f"peak in this process {peak / _MB:.1f} MB"


@pytest.mark.parametrize("limit_mb", ["1", "8192"], ids=["limit-1 MB", "limit-8 GB"])
def test_rejection_does_not_depend_on_the_memory_limit(monkeypatch, no_child, limit_mb):
    """Lowering or raising HEADRACE_PARSE_MEMORY_MB does not change the verdict: the budget is a constant"""
    monkeypatch.setenv(iso.MEMORY_ENV, limit_mb)
    error = _rejected(SHAPES["modest-123 MB"])
    assert "not below the built-in budget of 1 MB" in str(error) and error.transient is False


BOUNDARY = "import " + ".".join(["a" * 20479] * 16) + "\n"      # estimated at exactly 75 MB


@pytest.mark.parametrize("limit_mb, clause", [
    ("75", ", also not below the memory limit of 75 MB"),            # estimate = limit: the note is added (the recommendation categories rely on "not below the memory limit")
    ("76", None),                                   # estimate < limit: no mention of the limit, so nobody thinks raising it would help
    ("1", ", also not below the memory limit of 1 MB"),
], ids=["equal", "one-mb-above", "far-below"])
def test_limit_clause_only_when_the_estimate_reaches_the_limit(monkeypatch, no_child, limit_mb, clause):
    monkeypatch.setenv(iso.MEMORY_ENV, limit_mb)
    assert iso._measure_imports(BOUNDARY) == (iso._NAME_HEAVY, 75 * _MB)
    error = _rejected(BOUNDARY)
    assert str(error).endswith("not below the built-in budget of 1 MB" + (clause or "")) and error.transient is False
    assert ("not below the memory limit" in str(error)) is (clause is not None)


def test_default_limit_clause_for_the_verifier_shape(no_child):
    error = _rejected(SHAPES["verifier-astral-4 GB"])
    assert str(error).endswith(f", also not below the memory limit of {iso.DEFAULT_MEMORY_MB} MB")


def test_end_to_end_is_a_parse_error(no_child, tmp_path):
    source = SHAPES["modest-123 MB"]
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/z.py", source, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert result.go_ahead is False and len(errors) == 1 and "not below the built-in budget of 1 MB" in errors[0].message


def test_off_mode_still_parses_in_process(monkeypatch, no_child):
    monkeypatch.setenv(iso.MODE_ENV, "off")
    assert utils.parse_python_ast(SHAPES["dot-threshold-2 MB"], "m.py").body


# ---------- 3.13: checking many distinct files of this kind in a row does not accumulate resident memory ----------

def _distinct_heavy_file(tag):
    """A scaled-down version of the verifier's leak_many.py: 4 imports with 255 dots and segments of about 60
    characters (each estimated at about 63 MB; parsed in this process, each used to leave about 2 MB behind on
    3.13), with a marker in the first segment so that names differ between files"""
    return "".join("import " + ".".join([f"{tag}x{j:02d}" + "a" * 55] * 256) + "\n" for j in range(4))


@pytest.mark.skipif(iso._resident_bytes(os.getpid()) is None, reason="process resident memory is not available on this platform")
def test_checking_many_distinct_heavy_files_does_not_accumulate(monkeypatch, tmp_path):
    """Batches of 12 distinct files, 5 batches in a row; the batch with the smallest resident memory growth
    stays within 8 MB.
    Growth is measured before checking whether a subprocess was started: reverting to "trial parse first" makes
    each file add about 8 MB on 3.13 that never comes back (after the child's trial parse succeeds, this process
    parses again and the names stay interned), so this test fails on the growth first"""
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
        for i in range(12):
            results.append(checker.check_new_code(f"pkg/f{batch}_{i}.py", _distinct_heavy_file(f"b{batch}f{i:02d}"), {"files": []}))
        growth.append(iso._resident_bytes(os.getpid()) - before)
    # Check the growth first (reverting to "trial parse first" adds about 130 MB per batch on 3.13), then the
    # verdicts and subprocesses
    assert min(growth) <= 8 * _MB, f"resident growth per batch of 12 files {[round(g / _MB, 1) for g in growth]} MB"
    assert all(r.go_ahead is False and [v for v in r.violations if v.type == "parse_error"] for r in results)
    assert spawned == []
