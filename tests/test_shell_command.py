"""The one table of which program and flag run a shell command (design K10, section 2, fact 1, and Line 0, commit (1);
the lead's addendum of 2026-12-22: PowerShell is a shell in every family, and the table says the rule and its limits,
not a list of three flags): checkers.dangerous_calls.common.shell_command.

Held here: every pair of tests/shell_pairs.py has its one verdict; the flag that runs text is the rule of C++'s
_CPP_SHELL_COMMAND_FLAG (a letter cluster holding c), written again, with the same matches, and read linearly (a count of
the characters read, no clock: tests/_steps.py); no family asks the table yet (commit (1) moves nothing), so no
output of the check moves with it."""
import itertools
import re

import pytest

from _steps import grows_linearly, steps_of
from shell_pairs import PAIRS

from headrace.checkers.dangerous_calls.common import _option_letters, shell_command


@pytest.mark.parametrize("program, arguments, verdict, why", PAIRS, ids=[f"{p[0]} {p[1]}" for p in PAIRS])
def test_each_pair_has_its_one_verdict(program, arguments, verdict, why):
    assert shell_command(program, arguments) is verdict, why


def test_the_pairs_hold_both_verdicts_for_every_kind_of_shell():
    """Each kind the table holds has a pair that runs and a pair that does not (a test of a pass has its twin)"""
    kinds = {"posix": ("sh", "bash", "/bin/sh"), "env": ("env", "/usr/bin/env"), "cmd": ("cmd", "cmd.exe"),
             "powershell": ("powershell", "powershell.exe", "pwsh")}
    for kind, programs in kinds.items():
        verdicts = {verdict for program, _, verdict, _ in PAIRS if program in programs}
        assert verdicts == {True, False}, kind


def _strings(alphabet, longest):
    for length in range(longest + 1):
        for letters in itertools.product(alphabet, repeat=length):
            yield "".join(letters)


def test_the_flag_that_runs_text_is_the_rule_of_the_cpp_flag():
    """Every string of a small alphabet up to six long: an argument runs text exactly where C++'s flag matched it.
    Mutant: a flag without c taken, a digit taken as a letter, + read as -"""
    from headrace.checkers.dangerous_calls.cpp import _CPP_SHELL_COMMAND_FLAG
    for text in _strings("-+ca1C", 6):
        runs = text.startswith("-") and "c" in _option_letters(text)
        assert runs == bool(_CPP_SHELL_COMMAND_FLAG.match(text)), repr(text)


def test_the_flag_rule_reads_an_argument_linearly():
    """A long cluster is read once (the count grows four times for four times the text). Mutant: the cluster read
    again from each of its letters"""
    small, large, linear = grows_linearly(_option_letters, lambda n: "-" + "a" * n + "c")
    assert linear, (small, large)
    small, large, linear = grows_linearly(_option_letters, lambda n: "-" + "a" * n + "1")
    assert linear, (small, large)
    assert steps_of(_option_letters, "x" * 1000) <= 2  # no option: read no further than its first character


def test_a_long_argument_list_is_judged_in_one_pass():
    """Many options before the flag, and env before env: no argument is judged twice. Mutant: env followed by
    copying the rest at each step"""
    assert shell_command("bash", ["-l"] * 20000 + ["-c", "x"]) is True
    assert shell_command("env", ["env"] * 20000 + ["bash", "-c", "x"]) is True
    assert shell_command("cmd", ["/Q"] * 20000 + ["/c", "x"]) is True


def test_no_family_asks_the_table_yet():
    """Commit (1) of Line 0: the table is asked by nobody, so no verdict of the check moves with it (design K10,
    section 3; the lead's ruling, point 1). A family that asks it does so in its own announced commit, and strikes
    itself out of this test"""
    from pathlib import Path
    package = Path(__file__).resolve().parents[1] / "src" / "headrace"
    asking = sorted(path.name for path in package.rglob("*.py")
                    if path.name != "common.py"
                    and re.search(r"(?<!\w)shell_command\b", path.read_text(encoding="utf-8")))
    assert asking == []
