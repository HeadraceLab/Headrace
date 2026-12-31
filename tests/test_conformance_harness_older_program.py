"""The conformance harness is run against a program older than itself (tests/conformance/base_outputs.py: the base of
a gate or of a pregate runs the head's harness with its own src). A record type that the older program does not have
is read as "no value is one": the harness's conversion of a result does not ask for it then, and gives what it gave
before the type existed (the first meeting of K3's harness with main cf1dfff9, which has no result_notes.Cut, failed
the announced lane with an ImportError)."""
import sys
import types

from conformance import result_calls


class _Result:
    def __init__(self):
        self.risk_score = 0
        self.skipped_checks = ["a note"]
        self._hidden = 1


def test_a_program_without_the_cut_record_converts_as_before(monkeypatch):
    older = types.ModuleType("headrace.result_notes")  # a result_notes of a program from before design K3: no Cut
    monkeypatch.setitem(sys.modules, "headrace.result_notes", older)
    assert result_calls.cut_record() is None
    assert result_calls._plain(_Result()) == {"risk_score": 0, "skipped_checks": ["a note"]}
    assert result_calls._plain([("a", 1), "b"]) == [["a", 1], "b"]


def test_a_cut_of_a_program_that_has_it_comes_back_as_an_answer_gives_it():
    from headrace.core_result_json import skip
    from headrace.result_notes import Cut
    cut = Cut("budget", "a_row", "the words of the row", checks=("size",), file="src/a.py")
    record, as_json = result_calls.cut_record()
    assert record is Cut and as_json is skip
    assert result_calls._plain(cut) == skip(cut)
    assert result_calls._plain({"skips": [cut]}) == {"skips": [skip(cut)]}
