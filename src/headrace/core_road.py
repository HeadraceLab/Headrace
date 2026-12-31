"""
Core road - the one opening of every road (line R-C; the lead's ruling A of 2026-12-18, condition 2)

A road is where a call of Headrace starts: a command of the command line (cli.main), a tool call of the MCP server
(mcp_server._handle_tool_call), a call of the Python API (guard_checks, guard_analysis). A call has three things for
its length, each opened here and nowhere else at a road: one check operation (the files read for a package's names
are checked for change once in it: checkers.package_names.check_operation), one call of the second opinion's budget
(core_second_opinion_host.call) and one collector of the notes in hand (result_notes.check_in_hand: what the readers
of this call refused, named in its result). A road opens road() and so has all three or none; a block inside another
belongs to the outer call (each of the three already behaves so; the collector gives an inner call's notes to the outer
one).
"""

from contextlib import contextmanager
from typing import Iterator

from .checkers.package_names import check_operation
from .core_second_opinion_host import call
from .result_notes import Collector, check_in_hand


@contextmanager
def road() -> Iterator[Collector]:
    """One call of Headrace for the length of the block (see the module's docstring); yields the call's collector"""
    with check_operation(), call(), check_in_hand() as collector:
        yield collector
