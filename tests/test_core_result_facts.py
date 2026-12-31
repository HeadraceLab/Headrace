"""The facts of the result table (headrace.core_result_facts, stage S1 of the structure plan): each names an entry
point of its scope and a field of that scope, so that the conformance suite's exceptions derived from them are cells it
runs; and their count is S0's (226 cells left out, 13 cells with another value), with more left out since:
check --format sarif's timestamp (as check --format json's), and base (check --base) at report and at the entry points
of one file other than check's (12 cells); and the steps of the result design since (step 1, step 4); less the 12
cells step 5 of the result design closed (the rules' source in check's Markdown and both reports, the risk score in the
HTML report, the skipped checks and the rules' source in pre-commit); less the facts steps 2 and 3 closed (the
enforcement results, safe_write's answer, its analysis mode among them); less the 26 cells of the outputs for a person,
which step 7 moved to the sixth table (core_person_outputs)."""
from headrace.core_result_facts import DEPRECATED_CELLS, DIFFERS, LEAVES_OUT
from headrace.core_result_fields import BY_NAME, fields


def test_every_fact_names_an_entry_point_and_a_field_of_its_scope():
    for facts in (LEAVES_OUT, DIFFERS, DEPRECATED_CELLS):
        for (scope, entry), paths in facts.items():
            assert (scope, entry) in BY_NAME
            assert set(paths) <= {field.path for field in fields(scope)}, (scope, entry)


def test_the_count_of_the_facts_cells_is_the_one_stage_s0_listed():
    # + 4: baseline.moved_from (the identities design) at the entry points that leave the baseline counts out;
    # - 13: timestamp's cells, a deprecation entry since step 1 of the result design (DEPRECATED_CELLS); step 4
    # (report --format json takes check's shape) closes 59 cells left out (57 of S0's and the 2 of baseline.moved_from
    # at report) and 3 with another value (violations of a file and a directory, a directory's files), and turns the 2
    # of report's summary object into a deprecation entry: 60 of S0's cells closed and 2 deprecated, as the design's
    # section 11 counts them; - 12: the cells step 5 of the result design closed
    # + 7 - 3: the analysis mode at report --format json (one file; a directory's files[] and analysis_modes) and at
    # the four entry points of safe_write (step 5b, first part), less the 3 of report, which carries it through check's
    # fields since step 4
    # - 40 and - 8: step 2 of the result design closed the enforcement results' facts (file and thresholds at three
    # entry points, 33; check_after_write's baseline counts, 7; the counted filter, 4; check_after_write's fields, 4)
    # - 81: step 3 closed safe_write's facts (its fields, 56; the API's skipped_checks, 3; its violations, 15; the
    # forced write's baseline counts, 7): a write's result is its check; - 4: the analysis mode at safe_write's four
    # entry points, which its check carries since step 3
    # - 26: the cells of the outputs for a person, which the sixth table states since step 7 (core_person_outputs)
    # + 2 + 11 + 1: the MCP tool check_project (the designer's answer 14): base at its two entry points, its summary's
    # findings (violations and its ten keys), which omitted names, and its baseline.moved_from (ruling P2 (3))
    # + 1: the origin of a second opinion's finding (violations[].source, the designer's answer 40) in that summary
    # + 1: a size finding's within_range (design A) in that summary
    assert sum(len(paths) for paths in LEAVES_OUT.values()) == (226 + 1 + 12 + 4 - 13 - 59 - 12 + 7 - 3 - 40 - 81 - 4
                                                               - 26 + 2 + 11 + 1 + 1 + 1)
    assert sum(len(paths) for paths in DIFFERS.values()) == 13 - 3 - 2 - 8
    assert sum(len(paths) for paths in DEPRECATED_CELLS.values()) == 13 + 2
