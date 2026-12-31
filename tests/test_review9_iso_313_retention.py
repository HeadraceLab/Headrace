"""Parse isolation follow-up (iso-313): from 3.13 the parser interns identifiers permanently, so the budget
drops to 1 MB.

- The Python 3.13 parser keeps the identifiers it parses (including every prefix of a dotted name) interned in
  the process for good; they are not reclaimed after the syntax tree is freed (on 3.10-3.12 nothing remains
  after freeing). Import names within the budget are parsed directly in this process: under the old 64 MB
  budget, a name with an estimate of 63 MB left about 2 MB (ASCII) to 8 MB (non-ASCII: stored at 4 bytes per
  character plus a UTF-8 cache) behind for good. A long-running MCP server that repeatedly checks files with
  different names of this kind only ever grows in memory.
- Measured on 3.13: retention is linear in the estimate, about 1/30 of it for ASCII and about 1/7.4 for
  non-ASCII. In real code (standard library + site-packages) the largest import-name estimate is only 5.6 KB,
  and even a 256 KB budget never triggers. The budget drops to 1 MB on every version: names at or above the
  budget are rejected outright (since int-iso; a trial parse does not help, because after the child
  "succeeds" this process has to parse again anyway), and a single name parsed in this process retains at
  worst about 1 MB / 7.4 = 140 KB.
"""
import gc
import os
import sysconfig
import tracemalloc
import uuid
from pathlib import Path

import pytest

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
    monkeypatch.setenv(iso.MODE_ENV, "suspicious")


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


def _fresh_name(dots, segment, wide=False):
    """A brand-new name (the first segment carries a random string, so neither it nor any prefix has been
    parsed before): dots dots, every other segment segment characters long"""
    first = ("\U00010000" if wide else "") + "u" + uuid.uuid4().hex
    return ".".join([first] + [("ﷷ" if wide else "a") * segment] * dots)


def _just_below_budget(wide):
    """A brand-new name (40 dots) whose estimate is just below the budget; non-ASCII counts at the 4x expansion"""
    dots, budget = 40, iso.HEAVY_NAME_BUDGET
    segment = (budget // (16 * iso._BYTES_PER_CHAR * (iso._NFKC_EXPANSION if wide else 1))) // dots
    while True:
        name = _fresh_name(dots, segment, wide)
        verdict, estimate = iso._measure_imports("import " + name + "\n")
        if verdict == iso._NAME_OK:
            return name
        segment -= segment // 20 or 1


def _retained_after_parsing(names):
    """Memory (bytes) still held after parsing these names in this process, freeing the trees and collecting"""
    gc.collect()
    tracemalloc.start()
    try:
        base = tracemalloc.get_traced_memory()[0]
        for name in names:
            tree = utils.parse_python_ast("import " + name + "\n", "m.py")
            del tree
        gc.collect()
        return tracemalloc.get_traced_memory()[0] - base
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize("wide", [False, True], ids=["ascii", "non-ascii"])
def test_in_process_parsing_of_distinct_names_retains_little(no_child, wide):
    """After 20 distinct names with estimates just below the budget are parsed in this process (no
    subprocess), retention grows by no more than 20 x 256 KB (measured on 3.13: about 35 KB / 140 KB each;
    about 0 before 3.12). With the budget still at 64 MB each name would leave 2-8 MB behind, and this fails"""
    kept = min(_retained_after_parsing([_just_below_budget(wide) for _ in range(20)]) for _ in range(5))
    assert kept <= 20 * 256 * 1024, f"retained {kept / _MB:.2f} MB"


def test_budget_is_one_mb():
    assert iso.HEAVY_NAME_BUDGET == _MB


# An estimate of exactly 1 MB: 1 dot, two segments of 32767 a's each (a 65535-character name, 65536 with the
# space after the keyword): 1 x 65536 x 16 = 1 MB
AT_BUDGET = "import " + "a" * 32767 + "." + "a" * 32767 + "\n"
BELOW_BUDGET = "import " + "a" * 32767 + "." + "a" * 32766 + "\n"


def test_name_at_the_budget_is_rejected_without_a_child(no_child):
    """An estimate exactly at the budget is rejected outright (a definitive result), with no subprocess and
    certainly no parsing in this process"""
    assert iso._measure_imports(AT_BUDGET) == (iso._NAME_HEAVY, _MB)
    with pytest.raises(MemoryError, match="not below the built-in budget of 1 MB") as info:
        utils.parse_python_ast(AT_BUDGET, "m.py")
    assert info.value.transient is False


def test_name_just_below_the_budget_is_parsed_in_process(no_child):
    assert iso._measure_imports(BELOW_BUDGET) == (iso._NAME_OK, 0)
    assert utils.parse_python_ast(BELOW_BUDGET, "m.py").body


def _real_sources():
    for root in (Path(sysconfig.get_paths()["stdlib"]), SRC_PACKAGE):
        for dirpath, _, filenames in os.walk(root):
            for name in filenames:
                if name.endswith(".py"):
                    try:
                        yield Path(dirpath, name).read_bytes().decode("utf-8", "surrogateescape")
                    except OSError:
                        continue


def test_real_code_estimates_stay_far_below_the_budget(monkeypatch):
    """Every .py in the standard library plus this package's source: the largest import-name estimate is under
    1/64 of the budget (measured at about 5.6 KB), so the new budget never triggers"""
    sources = list(_real_sources())
    assert len(sources) > 500
    assert all(iso._scan_imports(source) == iso._NAME_OK for source in sources)
    monkeypatch.setattr(prescreen, "HEAVY_NAME_BUDGET", 1)              # report every estimate, then take the largest
    heaviest = max(iso._measure_imports(source)[1] for source in sources)
    assert 0 < heaviest <= _MB // 64, f"largest estimate {heaviest / 1024:.1f} KB"
