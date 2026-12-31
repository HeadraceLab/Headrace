"""One opening per road (line R-C; the lead's ruling A of 2026-12-18, condition 2): every road (a command of the
command line, a tool call of the MCP server, a call of the Python API) opens ONE context, headrace.core_road.road(),
which opens the three things a call has: one check operation (checkers.package_names.check_operation), one call of
the second opinion's budget (core_second_opinion_host.call) and one collector of notes in hand
(result_notes.check_in_hand). No road opens one of them without the others, because the road opens only road()."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "headrace"
# The three openings a road may not write itself (road() writes them, in core_road.py)
OPENINGS = re.compile(r"\b(check_operation|second_opinion_call|one_call|check_in_hand)\(\)")
ROADS = ["cli.py", "mcp_server.py", "guard_checks.py", "guard_analysis.py"]


def test_road_opens_the_operation_the_budget_call_and_the_collector():
    from headrace import core_second_opinion_host, result_notes
    from headrace.checkers import package_names
    from headrace.core_road import road
    assert package_names._OPERATION.get() is None and core_second_opinion_host._CALL.get() is None
    with road():
        assert package_names._OPERATION.get() is not None
        assert core_second_opinion_host._CALL.get() is not None
        assert result_notes.note_in_hand("in the road") is True
    assert result_notes.note_in_hand("after the road") is False


def test_the_roads_open_only_road():
    """The modules where the roads start write none of the three openings side by side; they open road()"""
    found = {name: OPENINGS.findall((SRC / name).read_text(encoding="utf-8")) for name in ROADS}
    assert found == {name: [] for name in ROADS}
    for name in ROADS:
        assert "road()" in (SRC / name).read_text(encoding="utf-8"), name
