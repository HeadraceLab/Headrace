"""prescreen._measure_names, characterized: the verdict and the estimates for seeded import statements (dotted
names short and long, aliases, line continuations), under several settings of the three module constants the code
reads. The digest was taken from the function in one piece, before the self-compliance cut of its early return from
the stream (design D-lexers, section 6), and holds the cut to the same results."""
import random

import pytest

from headrace import prescreen
from test_source_masking import _digest

PIECES = ["a", ".", "..", ",", " ", "(", ")", "b" * 40, "?", "\u00e9", "\n", "\\\n", "x.y.z", ".a" * 30, "as n", "*",
          "#", "\t"]
# (DOTTED_SEGMENTS, HEAVY_NAME_BUDGET, _SCAN_CHUNK) of each run; the first is the module's own
SETTINGS = [(256, 1024 * 1024, 64 * 1024), (3, 1024 * 1024, 64 * 1024), (256, 64, 64 * 1024), (4, 200, 7),
            (2, 40, 1)]
DIGESTS = ["404cc1eafc400b2b", "9ff1eff500d5f9ab", "d25c09d416224465", "5dc7eaf80dba9e3a", "b6413a3f5c56d832"]


def _results():
    rng = random.Random(4444)
    for _ in range(1500):
        text = "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 60)))
        yield prescreen._measure_names(text, 0, len(text))
        yield prescreen._measure_names(text, len(text) // 3, len(text))


def test_the_first_setting_is_the_module_default():
    assert SETTINGS[0] == (prescreen.DOTTED_SEGMENTS, prescreen.HEAVY_NAME_BUDGET, prescreen._SCAN_CHUNK)


@pytest.mark.parametrize("index", range(len(SETTINGS)))
def test_name_measures_are_the_characterized_ones(monkeypatch, index):
    dotted, budget, chunk = SETTINGS[index]
    monkeypatch.setattr(prescreen, "DOTTED_SEGMENTS", dotted)
    monkeypatch.setattr(prescreen, "HEAVY_NAME_BUDGET", budget)
    monkeypatch.setattr(prescreen, "_SCAN_CHUNK", chunk)
    assert _digest(_results()) == DIGESTS[index]


def _statements(seed: int):
    rng = random.Random(seed)
    for _ in range(1500):
        text = "".join(rng.choice(PIECES) for _ in range(rng.randint(1, 60)))
        yield text, len(text) // 3 * rng.randint(0, 1), len(text)


@pytest.mark.parametrize("index", range(len(SETTINGS)))
def test_the_stream_gives_the_measure_of_every_statement_the_early_return_does_not_take(monkeypatch, index):
    """_measure_stream holds the streaming scan; it reads the three constants from the module, as the tests patch
    them"""
    dotted, budget, chunk = SETTINGS[index]
    monkeypatch.setattr(prescreen, "DOTTED_SEGMENTS", dotted)
    monkeypatch.setattr(prescreen, "HEAVY_NAME_BUDGET", budget)
    monkeypatch.setattr(prescreen, "_SCAN_CHUNK", chunk)
    streamed = 0
    for text, start, end in _statements(4545 + index):
        dots = text.count(".", start, end)
        bound = dots * (end - start) * prescreen._expansion(text) * prescreen._BYTES_PER_CHAR
        if dots and (dots >= dotted or bound >= budget):
            streamed += 1
            assert prescreen._measure_names(text, start, end) == prescreen._measure_stream(
                text, start, end, dots, prescreen._expansion(text))
    assert streamed > 100


def test_the_early_return_does_not_reach_the_stream(monkeypatch):
    calls = []
    monkeypatch.setattr(prescreen, "_measure_stream", lambda *args: calls.append(args) or (prescreen._NAME_OK, 0, 0))
    assert prescreen._measure_names("import a.b, c", 7, 13) == (prescreen._NAME_OK, 0, 6 * prescreen._BYTES_PER_CHAR)
    assert prescreen._measure_names("import a, c", 7, 11) == (prescreen._NAME_OK, 0, 0)
    assert calls == []
    long_name = "import " + "a." * 300 + "b"
    assert prescreen._measure_names(long_name, 7, len(long_name)) == (prescreen._NAME_OK, 0, 0)
    assert calls == [(long_name, 7, len(long_name), 300, 1)]


def test_the_measure_hands_the_stream_to_its_own_function():
    """The cut of section 4.4 of the design: the chunked scan's names are read only by _measure_stream"""
    names = set(prescreen._measure_names.__code__.co_names)
    assert "_measure_stream" in names
    assert not names & {"_SCAN_CHUNK", "_SEPARATORS_AS_COMMA", "math", "_chunk_marks"}


def test_a_chunk_becomes_one_byte_per_character():
    """Parentheses become commas, non-ASCII characters and any ? become one byte each (? and a), so offsets hold"""
    assert prescreen._chunk_marks("import (a.b, c?)éx", 7, 18) == b",a.b, ca,?x"
    assert prescreen._chunk_marks("abc", 1, 1) == b""
    assert "_chunk_marks" in prescreen._measure_stream.__code__.co_names
