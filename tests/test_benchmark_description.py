"""The MCP tool benchmark says what it times (the designer's round, ruling D12.5): this project's repeat scan and refactoring
suggestions after three warm-up runs, so a first scan takes longer, and check_new_code on a built-in two-line sample.

Mutant: the description of before ("Runs the Headrace performance benchmark") -> every test here fails.
"""
import os
from pathlib import Path

import pytest

from headrace.benchmark import Benchmark, _load_test_codes
from headrace.tools import get_all_tools


def _description():
    return {t.get_name(): t for t in get_all_tools()}["benchmark"].get_schema()["description"]


def test_the_description_says_the_scan_rows_time_a_repeat_scan_after_three_warm_up_runs():
    description = _description()
    assert Benchmark().warmup_iterations == 3
    assert "this project" in description
    assert "scan_project and suggest_refactoring" in description
    assert "after three warm-up runs" in description
    assert "repeat scan" in description and "a first scan with no cache takes longer" in description


def test_the_description_says_check_new_code_checks_the_built_in_samples():
    description = _description()
    python, javascript = _load_test_codes([])
    assert python[1].count("\n") + 1 == 2 and javascript[1].count("\n") + 1 == 3
    assert "check_new_code checks a built-in two-line Python sample" in description
    assert "check_new_code_js a built-in three-line JavaScript sample" in description


@pytest.mark.parametrize("shape", ["directory", "socket"])
def test_a_named_file_that_is_no_regular_file_is_refused_with_a_value_error_that_names_it(tmp_path, monkeypatch, shape):
    """The lead's ruling on L4 of the second look at line R-C: the type stays NotRegularFile (a ValueError; main raised
    IsADirectoryError or another OSError), and its message names the file, so a person who named several can tell which"""
    import socket
    from headrace import Headrace
    from headrace.benchmark import benchmark_guard
    from headrace.safe_io import NotRegularFile
    monkeypatch.chdir(tmp_path)
    holder = None
    if shape == "directory":
        os.mkdir("named.py")
    else:
        if not hasattr(socket, "AF_UNIX"):
            pytest.skip("no UNIX sockets")
        holder = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        holder.bind("named.py")
    try:
        with pytest.raises(NotRegularFile, match=r"^named\.py: not a regular file$"):
            benchmark_guard(Headrace(str(tmp_path)), [Path("named.py")], iterations=1)
    finally:
        if holder is not None:
            holder.close()
