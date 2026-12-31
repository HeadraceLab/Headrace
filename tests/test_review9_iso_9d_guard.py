"""Review round 9, third follow-up (9d, parse isolation): overly heavy import names are compared to the
memory limit by their estimate.

- 9c handed import names whose dots stay below the threshold but whose worst-case estimate is too heavy to a
  trial parse in a subprocess. Under the default 1 GB limit, a 1 MB source with 255 dots and U+10000 as its
  first character used about 764 MB in the subprocess and "succeeded" within the limit, after which this
  process parsed it anyway at about 776 MB. guard now first compares the estimate with isolation_memory_limit_bytes():
  at or above the limit, no subprocess is started and the source is rejected outright as "code too complex";
  that verdict depends on the limit the user set, so per C9-1 it is marked transient=True (the cache signature
  does not include the limit, so it cannot be persisted). Estimates below the limit still go through the trial
  parse as before. Real code still never triggers.
- Since int-iso: every name whose estimate is at or above the budget (1 MB) is rejected outright with
  transient=False (it depends only on the constant budget), and when the estimate is also at or above the
  memory limit the reason adds ", also not below the memory limit of M MB" (the recommendation categories rely on these words);
  the limit no longer changes the verdict. The cases below are adjusted accordingly, and the "compare with the
  limit" cases now check this note.
"""
import sysconfig
import tracemalloc
from pathlib import Path

import pytest

from headrace import parse_isolation as iso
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
    monkeypatch.setattr(iso.subprocess, "Popen", lambda *a, **k: pytest.fail("no subprocess should be started"))


@pytest.fixture
def spy_child(monkeypatch):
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
    """The reviewer's three shapes: dots within the threshold, very long segments (every estimate is above 2 GB;
    the default 1 GB limit does not stop the ascii shape in the subprocess)"""
    if kind == "ascii":
        pieces = ["a" * segment] * (dots + 1)
    elif kind == "astral":
        pieces = ["\U00010000" + "a" * segment] + ["a" * segment] * dots
    else:
        pieces = ["\U00010000" + "ﷷ" * segment] + ["ﷷ" * segment] * dots
    return "import " + ".".join(pieces) + "\n"


def _estimate(name):
    wide = sum(c >= "\x80" for c in name)
    return name.count(".") * (len(name) - wide + wide * iso._NFKC_EXPANSION) * iso._BYTES_PER_CHAR


# 63 dots, 128,000 characters: estimated at 123 MB (over the 1 MB budget, so too heavy), actually about 5 MB to parse
MODEST = "import " + ".".join(["a" * 2000] * 64) + "\n"


# ---------- Estimate at or above the limit: no subprocess, rejected outright (transient=True) ----------

@pytest.mark.parametrize("kind, segment", [("ascii", 4089), ("astral", 4089), ("nfkc", 500)], ids=["ascii", "astral", "nfkc"])
@pytest.mark.parametrize("mode", ["suspicious", "all"])
def test_estimate_at_or_above_the_default_limit_is_rejected_without_a_child(monkeypatch, no_child, mode, kind, segment):
    monkeypatch.setenv(iso.MODE_ENV, mode)
    source = _long_segments(kind, segment)
    assert _estimate(source[7:-1]) >= iso.isolation_memory_limit_bytes() == iso.DEFAULT_MEMORY_MB * _MB

    def parse():
        with pytest.raises(MemoryError, match="^code too complex") as info:
            utils.parse_python_ast(source, "z.py")
        return info.value
    error, peak = _peak_increase(parse)
    assert "import statement" in str(error) and f"also not below the memory limit of {iso.DEFAULT_MEMORY_MB} MB" in str(error)
    assert error.transient is False                       # since int-iso: depends only on the constant budget, a definitive result
    assert peak < 8 * _MB, f"peak in this process {peak / _MB:.1f} MB"


def test_reported_estimate_matches_the_scan(monkeypatch, no_child):
    """The estimate in the reason is exactly the number the scan computed (rounded to MB)"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    source = _long_segments("astral", 4089)
    verdict, estimate = iso._measure_imports(source)
    # The scan also counts the space after the keyword as part of the name (conservative): the reference takes
    # everything from after import to the end of the statement
    assert verdict == iso._NAME_HEAVY and estimate == _estimate(source[len("import"):-1])
    with pytest.raises(MemoryError) as info:
        iso.guard(source)
    assert f"to take {estimate // _MB} MB" in str(info.value)


def _heavy_run(source, name):
    """The run the scan sees: from after import in the statement containing name up to the first boundary (a
    comma or the end of the statement); spaces and as aliases count as characters"""
    start = source.index(name)
    end = min(i for i in (source.find(",", start), source.find("\n", start)) if i >= 0)
    return source[source.rfind("import", 0, start) + len("import"):end]


@pytest.mark.parametrize("layout", [
    "{stmt}import os\n",
    "import os\n{stmt}",
    "{stmt}from os import path\n",
    "from os import path\n{stmt}x = 1\nimport sys\n",
    "{stmt}import {lighter}\n",                      # followed by one that is too heavy but with a smaller estimate (123 MB)
    "import {name}, {lighter}\n",                    # heavy then lighter in the same statement
    "import {name} as x, {lighter} as y\n",
], ids=["then-import", "after-import", "then-from", "between", "then-lighter-heavy", "same-statement", "same-statement-as"])
def test_heaviest_estimate_is_kept_across_statements(monkeypatch, no_child, layout):
    """Another import statement after an overly heavy name, or a lighter name after it in the same statement,
    must not overwrite the estimate with the later one: the heaviest is still the one compared with the limit,
    rejected outright without a subprocess"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    stmt = _long_segments("astral", 4089)
    name = stmt[len("import "):-1]
    source = layout.format(stmt=stmt, name=name, lighter=MODEST[len("import "):-1])
    assert iso._measure_imports(source) == (iso._NAME_HEAVY, _estimate(_heavy_run(source, name)))
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB, also not below the memory limit") as info:
        utils.parse_python_ast(source, "z.py")
    assert info.value.transient is False


# 15 dots, 20479 a's per segment: a 327679-character name, 327680 with the space after the keyword; estimate =
# 15 x 327680 x 16 = 78643200 B, exactly 75 MB
BOUNDARY = "import " + ".".join(["a" * 20479] * 16) + "\n"


@pytest.mark.parametrize("limit_mb, limit_clause", [("75", True), ("76", False)], ids=["equal", "one-mb-above"])
def test_estimate_exactly_equal_to_the_limit_gets_the_limit_clause(monkeypatch, spy_child, limit_mb, limit_clause):
    """Boundary: when the estimate equals the limit exactly (to the byte), the reason adds
    "also not below the memory limit of 75 MB" ("at or above"); with the limit 1 MB higher it does not.
    Both cases are rejected outright (since int-iso the verdict depends only on the budget), without a
    subprocess"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, limit_mb)
    verdict, estimate = iso._measure_imports(BOUNDARY)
    assert verdict == iso._NAME_HEAVY and estimate == 15 * 327680 * iso._BYTES_PER_CHAR == 75 * _MB
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB") as info:
        utils.parse_python_ast(BOUNDARY, "z.py")
    assert ("also not below the memory limit of 75 MB" in str(info.value)) is limit_clause
    assert info.value.transient is False and spy_child == []


def test_end_to_end_default_limit_is_a_parse_error(monkeypatch, no_child, tmp_path):
    """The reviewer's end-to-end reproduction: default limit, check_new_code; it used to get go_ahead while this
    process used about 776 MB"""
    from headrace.core import CoreChecker
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    source = _long_segments("astral", 4089)
    result = CoreChecker(tmp_path, "python", {"layers": []}, gitignore=None).check_new_code("pkg/evil.py", source, {"files": []})
    errors = [v for v in result.violations if v.type == "parse_error"]
    assert len(errors) == 1 and "code too complex" in errors[0].message


# ---------- Estimate below the limit: still trial-parsed as before ----------

def test_estimate_below_the_limit_is_rejected_by_the_budget(monkeypatch, no_child):
    """In 9d an estimate below the limit was still trial-parsed; since int-iso it is rejected outright by the
    budget, and the reason does not mention the limit (so nobody thinks raising the limit would help)"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "256")
    assert iso.HEAVY_NAME_BUDGET <= _estimate(MODEST[7:-1]) < 256 * _MB
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB$") as info:
        utils.parse_python_ast(MODEST, "m.py")
    assert info.value.transient is False


def test_lowering_the_limit_below_the_estimate_adds_the_limit_clause(monkeypatch, no_child):
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "100")
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB, also not below the memory limit of 100 MB") as info:
        utils.parse_python_ast(MODEST, "m.py")
    assert info.value.transient is False


def test_raising_the_limit_above_the_estimate_does_not_help(monkeypatch, no_child):
    """Raising the limit above the estimate (about 4 GB): in 9d the verifier's shape went back to a trial parse
    and was then parsed in this process (about 776 MB); since int-iso it is still rejected outright by the
    budget, only the reason no longer mentions the limit"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    monkeypatch.setenv(iso.MEMORY_ENV, "8192")
    source = _long_segments("astral", 4089)
    assert _estimate(source[7:-1]) < iso.isolation_memory_limit_bytes()
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB$") as info:
        utils.parse_python_ast(source, "m.py")
    assert info.value.transient is False


def test_off_mode_is_untouched(monkeypatch, no_child):
    monkeypatch.setenv(iso.MODE_ENV, "off")
    assert utils.parse_python_ast(MODEST, "m.py").body


# ---------- Real code: neither rejected nor trial-parsed ----------

def test_real_code_is_neither_rejected_nor_trial_parsed(monkeypatch, no_child):
    """Top-level standard library modules plus this package's source, at the default level and limit: guard
    lets everything through directly"""
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")
    paths = [p for p in Path(sysconfig.get_paths()["stdlib"]).glob("*.py")] + list(SRC_PACKAGE.rglob("*.py"))
    assert len(paths) > 100
    for path in paths:
        iso.guard(path.read_bytes().decode("utf-8", "surrogateescape"))
