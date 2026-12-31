"""The roots case of the MCP instructions differs from the plain one only by the budget, whatever the length of the
start directory (the Linux lanes of 2026-11-27; the join of Q1 and Q9 of 2026-11-27). Split out of
tests/test_mcp_client_roots.py, whose project it uses."""
import pytest

from headrace import Headrace
from _instructions_budget import budgeted_length
from _mcp_client import Client, close_all
from test_mcp_client_roots import _instructions, _project


@pytest.fixture(autouse=True)
def _servers_end():
    yield
    close_all()


def _after_lead(root, roots_lines):
    """The lines the roots case sends after its two first sentences, held against the plain summary's (no roots): the
    same lines but for the budget's pieces (the weights, the cycles sentence or its short form, the size sentence's long
    form), which the longer first
    sentences may leave out, and the pointer, said exactly when a piece of the plain summary was left out (the lead's
    rulings of 2026-12-04 on ID-1: a line left out at its default is no deviation and is not counted)"""
    from headrace.mcp_deviations import HEAD, POINTER, SHORT_POINTER
    from headrace.mcp_sections import (checked_families, cycle_families, cycle_sentence, size_sentences,
                                       weights_sentence)
    from headrace.mcp_server import server_instructions
    plain = server_instructions(Headrace(str(root))).splitlines()[1:]
    guard = Headrace(str(root))
    families = cycle_families(guard, checked_families(guard))
    pieces = [" " + weights_sentence(guard.config)] + [" " + cycle_sentence(guard.config, families, form)
                                                        for form in (False, True)]

    plain_size, long_size = size_sentences(guard)  # the size sentence's long form: the last kind (design A)

    def bare(lines):
        found = []
        for line in lines:
            line = line.replace(long_size, plain_size)
            for piece in pieces:
                line = line.replace(piece, "")
            found.append(line)
        return [line for line in found if line not in (POINTER, SHORT_POINTER) and not line.startswith(HEAD)]
    sent = roots_lines[2:]
    assert bare(sent) == bare(plain)
    left = any(piece in "\n".join(plain) and piece not in "\n".join(sent) for piece in pieces[:2])
    pointed = POINTER in sent or SHORT_POINTER in sent  # where it fits after the lines (the lead's ruling of 2026-12-04)
    assert pointed <= (left or POINTER in plain or SHORT_POINTER in plain), sent
    return sent


@pytest.mark.parametrize("shown", range(1, 121))
def test_the_roots_case_differs_from_the_plain_one_only_by_the_budget_whatever_the_path_length(
        tmp_path, monkeypatch, shown):
    """The roots case keeps every line of the plain summary but the cycles sentence, for every length of the start
    directory as the instructions show it (1 to path_shown's 120 characters): the test does not depend on the length
    of the platform's temporary directory (the Linux lanes of 2026-11-27)"""
    from headrace import mcp_sections
    from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS, server_instructions
    root = _project(tmp_path / "start")
    monkeypatch.chdir(root)
    monkeypatch.setattr(mcp_sections, "path_shown", lambda path: ("/" + "p" * shown)[:shown])
    lines = server_instructions(Headrace(str(root)), True).splitlines()
    assert lines[0] == mcp_sections.workspace_sentence(root)
    assert lines[2:] == _after_lead(root, lines)
    assert len("\n".join(lines)) <= INSTRUCTIONS_MAX_CHARS


@pytest.mark.parametrize("where", ["start", "d" * 130 + "/start"], ids=["short", "long"])
def test_the_instructions_begin_with_the_workspace_sentence(tmp_path, monkeypatch, where):
    from headrace.mcp_sections import at_width, path_shown
    from headrace.mcp_server import INSTRUCTIONS_MAX_CHARS
    root = _project(tmp_path / where)
    monkeypatch.chdir(root)
    text = _instructions(Client(), roots=True)
    lines = text.splitlines()
    assert lines[0] == ("Headrace checks the project in the client workspace root (enforcement_status names the "
                        f"directory in use); the rules below were read in '{at_width(path_shown(root))}', the directory "
                        "the server was started in.")
    # R8-7: the rules line says which rules apply without naming the start directory as the project again
    assert lines[1] == "The rules are the built-in default rules (no rules file was found)."
    # the sentence of new dependency cycles and the pointer have the lowest priority of the budget (brief cycle, the
    # lead's ruling on the review; ruling Q9): the roots case, whose two first sentences are longer, leaves out what
    # no longer fits and keeps everything else; the path's length decides what fits (_after_lead)
    assert lines[2:] == _after_lead(root, lines)
    assert budgeted_length(text, root) <= INSTRUCTIONS_MAX_CHARS  # at the width (tests/_instructions_budget.py)
