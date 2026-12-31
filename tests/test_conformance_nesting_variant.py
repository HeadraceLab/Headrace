"""The conformance projects hold a nesting limit (the lead's ruling on q24b's question): the variant "nesting" of
conformance.result_projects sets size.max_nesting, holds one function over the limit (src/case.py) and one file an
engine cannot measure (a generated Go file), so that thresholds.max_nesting, the finding and a note that begins
"nesting depth" are produced at the entry points; the other variants hold no nesting limit."""
from conformance.result_projects import VARIANTS, run_all

FINDING = "function 'BadName' exceeds 1 level of nesting (2 levels)"


def _runs(tmp_path_factory):
    return run_all(tmp_path_factory)


def test_the_variant_is_one_of_the_projects():
    assert "nesting" in VARIANTS


def test_the_variant_produces_the_threshold_the_finding_and_the_note(tmp_path_factory):
    run = _runs(tmp_path_factory)["nesting"]
    answer = run["file"][("api.check_file", "src/case.py")]
    assert answer["thresholds"]["max_nesting"] == 1
    assert FINDING in [v["message"] for v in answer["violations"]]
    directory = run["directory"]["cli.check.json"]
    assert directory["thresholds"]["max_nesting"] == 1
    assert "nesting depth (generated file)" in directory["skipped_checks"]


def test_no_other_variant_has_a_nesting_limit(tmp_path_factory):
    for variant, run in _runs(tmp_path_factory).items():
        if variant != "nesting":
            assert "max_nesting" not in run["directory"]["cli.check.json"]["thresholds"], variant
