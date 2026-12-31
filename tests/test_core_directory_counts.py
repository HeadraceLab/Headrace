"""The counted summaries of check <dir> below both front ends (core_directory_counts, stream dir-move of 2026-11-29):
the layer violations, the unmeasured functions and the unread sources as JSON keys of the summary, with no line of an
output format; cli_check_counts and cli_report re-export the names they moved, as the very same objects."""
from headrace.core_directory_counts import add_layer_violations, add_unread_sources


def test_the_unread_sources_are_a_key_and_the_data_of_their_line():
    summary = add_unread_sources({"json": {}}, ["tools/a.lua", "tools/b.lua", "x.rb"])
    assert summary["json"] == {"unread_sources": {"total": 3, "by_extension": {".lua": 2, ".rb": 1}}}
    assert summary["unread"] == ["tools/a.lua", "tools/b.lua", "x.rb"]
    assert "text" not in summary and "markdown" not in summary


def test_without_a_layer_violation_the_summary_gains_no_key():
    assert add_layer_violations({"json": {}}, []) == {"json": {}}


def test_the_command_line_re_exports_the_counts_as_the_same_objects():
    from headrace import cli_check_counts, cli_report, core_directory_counts
    for name in ("layer_violations", "add_counts", "add_layer_violations", "UNREAD_FUNCTIONS_NOTE",
                 "counted_unread_notes", "unmeasured_functions", "add_unmeasured_functions"):
        assert getattr(cli_check_counts, name) is getattr(core_directory_counts, name), name
    assert cli_report.add_unread_sources is core_directory_counts.add_unread_sources
