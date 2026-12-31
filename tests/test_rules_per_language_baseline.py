"""What D1 takes from D2 so that it merges on its own (ruling V9; design 0.3, sections 2.4 and 6): the baseline
records the size limits of each family whose rules set one and rules check's note about other limits is said per
family; an entry of size.overrides is linted against each family's limits (a soft threshold that does not fit a
family is ignored for that family alone, with a warning; one that fits no level is dropped at load and reported;
a whole entry is never voided: design 0.3.1, test 13)."""
import json
import sys

import yaml

from _size_limits import recorded as family_record
from test_rules_per_language_sources import _guard

GO_LIMITS = {"size": {"max_file_lines": 300}, "languages": {"go": {"size": {"max_file_lines": 400}}}}


def _cli(tmp_path, monkeypatch, capsys, *args):
    from headrace.cli import main
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["headrace", *args])
    try:
        main()
    except SystemExit:
        pass
    return capsys.readouterr().out


def _write_rules(tmp_path, rules):
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")


def _rules_check(tmp_path, level):
    from headrace.cli_rules import lint_rules
    return [f["message"] for f in lint_rules(tmp_path) if f["level"] == level]


def test_the_baseline_records_the_limits_of_each_family_whose_rules_set_one(tmp_path, monkeypatch, capsys):
    _guard(tmp_path, GO_LIMITS)
    _cli(tmp_path, monkeypatch, capsys, "baseline")
    recorded = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    assert recorded["max_file_lines"] == 300
    # the state of methods per class of the JS/TS files is recorded whether or not their rules set a limit (NS11 A)
    # js: its built-in limits differ from the project's (design A), its methods per class off
    assert recorded["by_family"] == {"js": family_record("js", max_file_lines=300),
                                     "go": family_record("go", max_file_lines=400)}
    assert not [m for m in _rules_check(tmp_path, "warning") if "other size limits" in m]
    _write_rules(tmp_path, {**GO_LIMITS, "languages": {"go": {"size": {"max_file_lines": 450}}}})
    assert [m for m in _rules_check(tmp_path, "warning") if "other size limits" in m] == [
        "the baseline was taken under other size limits of the family go; headrace baseline --force takes a new one"]


def test_without_family_limits_the_baseline_records_what_main_records(tmp_path, monkeypatch, capsys):
    _guard(tmp_path, {"size": {"max_file_lines": 300}, "languages": {"go": {"naming": {"functions": "camelCase"}}}})
    _cli(tmp_path, monkeypatch, capsys, "baseline")
    recorded = json.loads((tmp_path / ".headrace" / "baseline.json").read_text(encoding="utf-8"))["thresholds"]
    # main recorded no by_family; design A records js and go, whose built-in limits differ from the project's
    assert recorded["by_family"] == {"js": family_record("js", max_file_lines=300),
                                     "go": family_record("go", max_file_lines=300)}
    _write_rules(tmp_path, GO_LIMITS)
    assert [m for m in _rules_check(tmp_path, "warning") if "other size limits" in m] == [
        "the baseline was taken under other size limits of the family go; headrace baseline --force takes a new one"]


def test_a_soft_threshold_of_an_override_that_does_not_fit_a_family_is_ignored_there_with_a_warning(tmp_path):
    """Design 0.3, section 2.4 and test 6: one entry fits Go (limit 80) and not Python (the shared 20)"""
    rules = {"size": {"max_function_lines": 20, "overrides": [{"pattern": "internal/**", "warn_function_lines": 30,
                                                               "max_file_lines": 99}]},
             "languages": {"go": {"size": {"max_function_lines": 80}}}}
    guard = _guard(tmp_path, rules)
    (tmp_path / "internal" / "x.py").write_text("X = 1\n", encoding="utf-8")
    go, py = guard.check_file("internal/svc/svc.go").thresholds, guard.check_file("internal/x.py").thresholds
    assert (go["warn_function_lines"], go["max_file_lines"]) == (30, 99)
    assert (py["warn_function_lines"], py["max_file_lines"]) == (None, 99)  # the other keys of the entry apply
    assert _rules_check(tmp_path, "error") == []
    assert [m for m in _rules_check(tmp_path, "warning") if "size.overrides" in m] == [
        "size.overrides item 1 ('internal/**'): warn_function_lines (30) is not below max_function_lines (20) for the "
        "family python, so it is ignored for that family's files",
        # the JS/TS files of the project are read too (the lead's ruling 6 after the fourth look: the families read)
        "size.overrides item 1 ('internal/**'): warn_function_lines (30) is not below max_function_lines (20) for the "
        "family js = JavaScript + TypeScript, so it is ignored for that family's files"]


def test_a_soft_threshold_of_an_override_below_a_family_s_lower_limit_is_reported_per_family(tmp_path):
    """Finding 7 of the review: shared 50, Go 30, an entry's soft threshold 45"""
    rules = {"size": {"max_function_lines": 50, "overrides": [{"pattern": "internal/**", "warn_function_lines": 45}]},
             "languages": {"go": {"size": {"max_function_lines": 30}}}}
    _guard(tmp_path, rules)
    assert [m for m in _rules_check(tmp_path, "warning") if "size.overrides" in m] == [
        "size.overrides item 1 ('internal/**'): warn_function_lines (45) is not below max_function_lines (30) for the "
        "family go, so it is ignored for that family's files"]


def test_a_soft_threshold_that_fits_no_level_is_dropped_at_load_and_reported_and_the_entry_stays(tmp_path):
    rules = {"size": {"max_function_lines": 20, "overrides": [{"pattern": "internal/**", "warn_function_lines": 90,
                                                               "max_file_lines": 99}]},
             "languages": {"go": {"size": {"max_function_lines": 80}}}}
    guard = _guard(tmp_path, rules)
    assert guard.config["size"]["overrides"] == [{"pattern": "internal/**", "max_file_lines": 99}]
    assert guard.check_file("internal/svc/svc.go").thresholds["max_file_lines"] == 99
    assert ("rules file .headrace/rules.yaml: size.overrides item 1 ('internal/**'): warn_function_lines should be a "
            "positive integer less than max_function_lines (20) or than a family's max_function_lines (80), using the "
            "value of size") in _rules_check(tmp_path,
                                                                                                          "error")


def test_a_shared_soft_threshold_above_a_family_s_lower_limit_is_a_warning_of_that_family(tmp_path):
    """RR3 (review finding 8): the shared soft threshold against a family's lower limit follows the rule of an entry's:
    not used for that family, a warning, no error"""
    _guard(tmp_path, {"size": {"warn_function_lines": 45}, "languages": {"go": {"size": {"max_function_lines": 40}}}})
    assert _rules_check(tmp_path, "error") == []
    assert [m for m in _rules_check(tmp_path, "warning") if "size.warn_function_lines" in m] == [
        "size.warn_function_lines should be a positive integer less than max_function_lines (40) for the family go, "
        "ignored for that family's files"]  # the words of every result's note (ruling 4 after the third look)


def test_a_family_s_soft_threshold_above_an_entry_s_lower_limit_is_a_warning(tmp_path):
    """RR3 (review finding 9): a family's own soft threshold under an override's lower limit"""
    rules = {"size": {"overrides": [{"pattern": "internal/gen/**", "max_function_lines": 50}]},
             "languages": {"go": {"size": {"max_function_lines": 80, "warn_function_lines": 60}}}}
    guard = _guard(tmp_path, rules)
    assert guard.check_file("internal/gen/gen.go").thresholds["warn_function_lines"] is None
    assert guard.check_file("internal/svc/svc.go").thresholds["warn_function_lines"] == 60
    assert [m for m in _rules_check(tmp_path, "warning") if "not below" in m] == [
        "languages.go.size.warn_function_lines (60) is not below max_function_lines (50) of size.overrides item 1 "
        "('internal/gen/**'), so it is ignored for that family's files under it"]


def test_the_message_for_a_soft_threshold_dropped_at_load_names_every_level_s_limit(tmp_path):
    """RR3 (review finding 13)"""
    rules = {"size": {"max_function_lines": 50, "overrides": [{"pattern": "internal/**", "warn_function_lines": 90}]},
             "languages": {"go": {"size": {"max_function_lines": 40}}, "python": {"size": {"max_function_lines": 80}}}}
    _guard(tmp_path, rules)
    assert ("rules file .headrace/rules.yaml: size.overrides item 1 ('internal/**'): warn_function_lines should be a "
            "positive integer less than max_function_lines (50) or than a family's max_function_lines (40, 80), "
            "using the value of size") in _rules_check(tmp_path, "error")
