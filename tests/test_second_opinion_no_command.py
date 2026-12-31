"""Test 1 of the second opinion's design (section 9): with no `command` in the rules, every output of every entry
point equals the base's on the conformance projects, byte for byte: every check result of a file and of a directory
at every entry point, `rules check`, enforcement_status and the MCP instructions.

The digests of the base are in tests/conformance/second_opinion_base.json (conformance.base_outputs says how the file
is written). An output that differs is named by its key: "<variant>|file|<entry point>|<path>",
"<variant>|directory|<entry point>" or "<variant>|other|<name>", and the standard error, exit codes and listing of
.headrace/ of each such call under the same key with "|stderr", "|exit" and "|.headrace" added.

Since the systemic guards (guard 2), an output may differ when tests/conformance/announced.json announces it; the
frozen table is written again by the merge into main (not by a branch), which empties announced.json.
"""
import json
import os

import pytest

from conformance.announced import load, too_wide, unannounced
from conformance.base_outputs import FROZEN, collect, environment


@pytest.fixture(scope="module")
def outputs(tmp_path_factory):
    return collect(tmp_path_factory)


def _frozen():
    """The base's digests for this environment (with the tree-sitter extra or without)"""
    return json.loads(FROZEN.read_text(encoding="utf-8"))[environment()]


def test_the_variable_is_not_set():
    """The comparison is of a host that has enabled nothing (design D3.7)"""
    assert "HEADRACE_EXTERNAL_COMMANDS" not in os.environ


def test_every_output_equals_main_s_or_is_announced(outputs):
    """Guard 2 of the systemic guards: an output that differs from the frozen one, or is new or gone, matches an entry
    of conformance/announced.json (scripts/outputs_diff.py shows the texts and the entry each matches)"""
    stray = unannounced(_frozen(), outputs, load())
    assert not stray, f"{len(stray)} outputs differ from main's and are not announced, the first: {stray[:10]}"


def test_every_entry_is_exact(outputs):
    """An entry of announced.json matches its changed outputs and nothing else (stale or too wide fails)"""
    assert too_wide(_frozen(), outputs, load()) == []


def test_the_outputs_hold_standard_error_exit_codes_and_the_files_written(outputs):
    """Guard 2: standard error, the exit code of a command and the listing of .headrace/ after each call are outputs"""
    for suffix in ("|stderr", "|exit", "|.headrace"):
        assert any(key.endswith(suffix) for key in outputs), suffix
