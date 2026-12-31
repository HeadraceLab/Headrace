"""Step 4 of the accepted design of the result of a check: `report --format json` takes check's shape additively, and a
one-file report covers that file only (the design's report sections of its outputs, before and after; the designer's answers 1 A, 9 B and
his note on smaller choice 10), on the design's example project (section 3): seven checked files, two layers, 40
lines per file, dangerous calls on, a baseline that accepts the size finding of src/legacy.py (which here defines no
function, so the project has six).

During this release every key report gives today stays at its place with its value (its summary object deprecated,
frozen: a one-file report's copies keep the project's numbers); the result's fields follow at the top level in
check --format json's order, computed by check's own functions, then the report's own numbers."""
import json

import pytest

from conformance.entry_calls import cli

EXAMPLE = {
    "src/views/cart.py": "from src.repositories.store import load\n\n\ndef ShowCart(expr):\n"
                         "    return eval(expr) + load()\n",
    "src/pricing.py": "def Total(items):\n    return sum(items)\n",
    "src/legacy.py": "".join(f"# note {n}\n" for n in range(43)) + "VALUE = 1\nOTHER = 2\n",
    "src/repositories/store.py": "def load():\n    return 1\n",
    "tests/test_pricing.py": "from src.pricing import Total\n\n\ndef test_total():\n    assert Total([1]) == 1\n",
    "tests/test_legacy.py": "import src.legacy\n\n\ndef test_legacy():\n    assert src.legacy.VALUE == 1\n",
    "tests/test_store.py": "from src.repositories.store import load\n\n\ndef test_store():\n    assert load() == 1\n",
}
RULES = ("layers:\n- name: views\n  pattern: src/views/**\n  forbidden_dependencies:\n  - repositories\n"
         "- name: repositories\n  pattern: src/repositories/**\n  forbidden_dependencies: []\n"
         "size:\n  max_file_lines: 40\n  max_function_lines: 50\n  max_class_methods: 20\n"
         "forbidden_patterns:\n  dangerous_calls: true\n")
# report's keys of today, in their order, which stay at their places
HEAD = ["summary", "files", "violations", "suggestions", "skipped_checks"]
FILE_HEAD = ["summary", "files", "violations", "suggestions", "skipped_checks"]


@pytest.fixture(scope="module")
def example(tmp_path_factory):
    """The example project, its baseline made while cart.py and pricing.py are away (it accepts the size finding)"""
    root = tmp_path_factory.mktemp("example")
    for rel, text in {".headrace/rules.yaml": RULES, **EXAMPLE}.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    away = {rel: EXAMPLE[rel] for rel in ("src/views/cart.py", "src/pricing.py")}
    for rel in away:
        (root / rel).unlink()
    assert cli(root, "baseline")[0] == 0
    for rel, text in away.items():
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _json(root, *argv):
    code, out = cli(root, *argv, "--format", "json")
    return code, json.loads(out)


def test_a_directory_report_keeps_today_s_keys_first_then_check_s_fields_then_its_own_numbers(example):
    _, check = _json(example, "check", ".")
    code, report = _json(example, "report", ".")
    assert code == 0  # report's exit code stays 0 whatever the verdict
    fields = [key for key in check if key not in HEAD and key != "summary"]
    assert list(report) == HEAD + fields + ["total_files", "total_functions", "total_cycles"]
    assert fields[:7] == ["file", "risk_score", "go_ahead", "skips", "thresholds", "risk_level", "baseline"]
    assert {key: report[key] for key in fields} == {key: check[key] for key in fields}
    assert (report["total_files"], report["total_functions"], report["total_cycles"]) == (7, 6, 0)
    assert report["risk_score"] == 55 and report["go_ahead"] is False and report["file"] == "."
    assert report["layer_violations"] == {"total": 1, "by_pair": [{"source": "views", "target": "repositories",
                                                                   "count": 1}]}


def test_a_directory_report_keeps_its_summary_object_with_every_key(example):
    _, report = _json(example, "report", ".")
    assert report["summary"] == {
        "total_files": 7, "total_functions": 6, "total_violations": 6, "total_cycles": 0, "go_ahead": False,
        "failed_files": 1, "max_risk_score": 55, "verdict": "❌ 1 file does not pass: src/views/cart.py",
        "files_checked": 7, "files_not_checked": {"total": 0, "by_kind": {}},
        "baseline": {"file": ".headrace/baseline.json", "known": 1, "new": 5, "worsened": 0, "fixed": 0},
        "unread_sources": {"total": 0, "by_extension": {}}}


def test_each_file_entry_gains_check_s_score_points_and_block_reason(example):
    _, check = _json(example, "check", ".")
    _, report = _json(example, "report", ".")
    entries = {entry["file"]: entry for entry in report["files"]}
    assert entries == {entry["file"]: entry for entry in check["files"]}
    cart = entries["src/views/cart.py"]
    assert list(cart) == ["file", "risk_score", "go_ahead", "risk_level", "violations_count", "skipped_checks",
                          "skips", "score_points", "block_reason", "analysis_mode"]  # (skips: design K3)
    assert cart["score_points"] == {"dependency": 30, "naming": 10, "pattern": 10, "test_presence": 5}
    assert cart["block_reason"] == "error-level violations exist"
    assert list(entries["src/repositories/store.py"])[-3:] == ["skipped_checks", "skips", "analysis_mode"]


def test_each_violation_gains_its_suggestion_after_its_keys_and_marks(example):
    _, report = _json(example, "report", ".")
    dependency = next(v for v in report["violations"] if v["type"] == "dependency")
    assert list(dependency) == ["type", "severity", "message", "file", "line", "baseline", "suggestion", "rule_id",
                                "rule_source"]  # then the rule (the designer's answer 2)
    assert dependency["suggestion"] == "consider decoupling through an interface or dependency injection"


def test_the_report_carries_no_sentence_of_the_result_during_this_release(example):
    """Question 1 A: the sentence of check is not in report --format json until summary becomes it"""
    _, check = _json(example, "check", ".")
    _, report = _json(example, "report", ".")
    assert isinstance(report["summary"], dict)
    assert check["summary"] not in json.dumps(report, ensure_ascii=False)


def test_a_one_file_report_gives_check_s_fields_of_that_file_and_its_own_function_count(example):
    _, check = _json(example, "check", "src/views/cart.py")
    code, report = _json(example, "report", "src/views/cart.py")
    assert code == 0
    fields = [key for key in check if key not in FILE_HEAD]
    assert fields == ["file", "risk_score", "go_ahead", "skips", "thresholds", "risk_level", "baseline",
                      "score_points", "block_reason", "analysis_mode"]  # (skips: design K3)
    assert list(report) == FILE_HEAD + fields + ["total_functions"]
    assert {key: report[key] for key in fields} == {key: check[key] for key in fields}
    assert report["total_functions"] == 1


def test_a_one_file_report_keeps_its_frozen_copies_with_the_project_s_numbers(example):
    """Smaller choice 10 with the designer's note: the deprecated summary keeps today's values (the project's totals);
    the frozen files list keeps its one entry of six keys"""
    _, report = _json(example, "report", "src/views/cart.py")
    summary = report["summary"]
    assert (summary["total_files"], summary["total_functions"], summary["total_cycles"]) == (7, 6, 0)
    assert summary["files_checked"] == 1 and summary["total_violations"] == 4
    assert [list(entry) for entry in report["files"]] == [["file", "risk_score", "go_ahead", "risk_level",
                                                           "violations_count", "skipped_checks"]]


def test_a_one_file_report_lists_only_the_suggestions_that_name_the_file(example):
    _, cart = _json(example, "report", "src/views/cart.py")
    _, legacy = _json(example, "report", "src/legacy.py")
    _, whole = _json(example, "report", ".")
    assert [s["file"] for s in whole["suggestions"]] == ["src/legacy.py"]
    assert cart["suggestions"] == [] and legacy["suggestions"] == whole["suggestions"]


def test_the_report_s_top_level_follows_check_s_layout_without_a_second_change(example, monkeypatch):
    """A slot added to check's layout appears in report: the report's layout splices check's"""
    from headrace import core_result_layouts
    for layout in ("cli.check.json:file", "cli.check.json:directory"):
        monkeypatch.setitem(core_result_layouts.LAYOUTS, layout,
                            core_result_layouts.LAYOUTS[layout] + ("probe_slot@probe",))
    from headrace import core_result_json
    monkeypatch.setitem(core_result_json._VARIANTS, "probe_slot@probe", lambda slot: slot.source.file)
    _, check = _json(example, "check", "src/pricing.py")
    _, report = _json(example, "report", "src/pricing.py")
    assert check["probe_slot"] == report["probe_slot"] == "src/pricing.py"
    _, report = _json(example, "report", ".")
    assert list(report)[-4:] == ["probe_slot", "total_files", "total_functions", "total_cycles"]
    assert report["probe_slot"] == "."


def test_a_slot_added_to_check_s_file_entries_reaches_each_entry_of_a_directory_report(example, monkeypatch):
    from headrace import core_result_json, core_result_layouts
    monkeypatch.setitem(core_result_layouts.LAYOUTS, "cli.check.json:files[]",
                        core_result_layouts.LAYOUTS["cli.check.json:files[]"] + ("probe_entry@probe",))
    monkeypatch.setitem(core_result_json._VARIANTS, "probe_entry@probe", lambda slot: "probe " + slot.source.file)
    _, check = _json(example, "check", ".")
    _, report = _json(example, "report", ".")
    assert [entry["probe_entry"] for entry in report["files"]] == [entry["probe_entry"] for entry in check["files"]]
    assert all(list(entry)[-1] == "probe_entry" and entry["probe_entry"] == "probe " + entry["file"]
               for entry in report["files"])
    _, single = _json(example, "report", "src/pricing.py")
    assert "probe_entry" not in single["files"][0]  # a one-file report's entry is frozen


def test_a_computed_directory_slot_added_to_check_reaches_the_report_s_top_level(example, monkeypatch):
    """The kind of slot step 5b's analysis_modes is: computed where the directory's summary is made"""
    from headrace import core_directory, core_result_layouts
    for layout in ("cli.check.json:directory", "cli.check.json:counts"):  # counts: the slots the summary may hold
        monkeypatch.setitem(core_result_layouts.LAYOUTS, layout,
                            core_result_layouts.LAYOUTS[layout] + ("probe_count@computed",))
    made = core_directory.check_summary

    def with_probe(root, file_results, checked, scan_result=None):
        summary = made(root, file_results, checked, scan_result)
        summary["json"]["probe_count"] = len(file_results)
        return summary
    monkeypatch.setattr(core_directory, "check_summary", with_probe)
    _, check = _json(example, "check", ".")
    _, report = _json(example, "report", ".")
    assert check["probe_count"] == report["probe_count"] == 7
    assert list(report)[-4:] == ["probe_count", "total_files", "total_functions", "total_cycles"]


def test_no_slot_of_check_s_layouts_shares_a_name_with_a_report_key_but_the_stated_ones():
    """A slot of check's layouts named as one of report's own keys is not spliced (report's own slot wins): the names
    shared today are report's keys of before that give check's value at the same place (held by the identity test),
    and summary, report's deprecated object; a new shared name fails here instead of vanishing from the report"""
    from headrace.core_result_layouts import LAYOUTS, SPLICE

    def keys(layout):
        return {name.partition("@")[0] for name in LAYOUTS[layout] if not name.startswith(SPLICE)}
    shared = {layout: keys(layout) & keys(splice[len(SPLICE):]) for layout in LAYOUTS for splice in LAYOUTS[layout]
              if splice.startswith(SPLICE)}
    head = {"summary", "files", "violations", "skipped_checks", "unmeasured_functions", "unreadable_dirs"}
    assert shared == {"cli.report.json:file": head - {"files"},
                      "cli.report.json:directory": head,
                      "cli.report.json:files[]": {"file", "risk_score", "go_ahead", "risk_level", "violations_count",
                                                  "skipped_checks"}}
