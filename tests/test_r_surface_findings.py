"""The r section's project and artifact findings in check (decisions Addendum 6: --severity applies to them, and they
are given in directory mode only), review round 1 items F2 and F49 on top of tests/test_r_surface.py section 49.

Each docstring names the mutants run against the implementation (each killed, then restored byte for byte).
"""
import json
import sys

from test_r_surface import R_TYPES, _templated


def _check(monkeypatch, capsys, *argv):
    from headrace.cli import main
    monkeypatch.setattr(sys, "argv", ["headrace", "check", *argv])
    code = main()
    return code, capsys.readouterr().out


def test_severity_error_drops_the_merged_warnings_and_keeps_the_errors(tmp_path, monkeypatch, capsys):
    """check <dir> --severity error on the broken r_pipeline project: the misplaced artifact (a warning) is left out
    of the listing, of its file's count and of the summary's counts, while the project errors (renv.lock, .gitignore,
    the source() outside the entry point) stay, in the JSON and the text output. Mutant (review F2, M31): the merged
    results passed to make_result unfiltered (raw.violations for _filter_violations(raw.violations, severity))"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    _, out = _check(monkeypatch, capsys, str(root), "--severity", "error", "--format", "json")
    data = json.loads(out)
    found = {(v["type"], v["file"]) for v in data["violations"] if v["type"] in R_TYPES}
    assert ("artifact_placement", "results.rds") not in found
    assert {("script_structure", "renv.lock"), ("script_structure", ".gitignore")} <= found
    assert all(v["severity"] == "error" for v in data["violations"])
    counts = {entry["file"]: entry["violations_count"] for entry in data["files"]}
    assert counts.get("results.rds", 0) == 0 and counts["renv.lock"] >= 1
    assert " 0 warnings" in data["summary"]
    _, text = _check(monkeypatch, capsys, str(root), "--severity", "error")
    assert "results.rds" not in text and "renv.lock" in text and "[artifact_placement]" not in text


def test_severity_warning_keeps_the_artifact_warning(tmp_path, monkeypatch, capsys):
    """--severity warning keeps the artifact warning and the errors. Mutant: the filter given 'error' for every
    level"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    _, out = _check(monkeypatch, capsys, str(root), "--severity", "warning", "--format", "json")
    found = {(v["type"], v["file"]) for v in json.loads(out)["violations"] if v["type"] in R_TYPES}
    assert {("artifact_placement", "results.rds"), ("script_structure", "renv.lock")} <= found


def test_a_single_file_check_carries_no_project_finding(tmp_path, monkeypatch, capsys):
    """check <file> on a file of the broken r_pipeline project gives that file's own findings and none of the project
    or artifact findings (renv.lock, .gitignore, results.rds), which are given in directory mode only (review F49).
    Mutant: the single-file path merging _with_project_findings"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    _, out = _check(monkeypatch, capsys, str(root / "scripts" / "load.R"), "--format", "json")
    files = {v["file"] for v in json.loads(out)["violations"]}
    assert files <= {"scripts/load.R"}
    assert not files & {"renv.lock", ".gitignore", "results.rds"}


def _with_rules(root, **extra):
    import yaml
    path = root / ".headrace" / "rules.yaml"
    rules = yaml.safe_load(path.read_text(encoding="utf-8"))
    rules.update(extra)
    path.write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _r_found(monkeypatch, capsys, command, root):
    from headrace.cli import main
    monkeypatch.setattr(sys, "argv", ["headrace", command, str(root), "--format", "json"])
    main()
    data = json.loads(capsys.readouterr().out)
    return {(v["type"], v["file"]) for v in data["violations"] if v["type"] in R_TYPES}, data


def test_the_project_findings_honour_the_exemptions(tmp_path, monkeypatch, capsys):
    """An exempted script gets no "only run.R may source()" error and an artifact under an exempted directory is not
    reported, in check <dir> and in report, as check <file> and pre_flight_check exempt them; the project
    requirements (renv.lock, .gitignore) stay (decisions Addendum 11, D1). Mutant: _with_project_findings without
    the exemption filter"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "r_objects").mkdir()
    (root / "r_objects" / "d.rds").write_text("rds\n", encoding="utf-8")
    _with_rules(root, exemptions=[{"pattern": "scripts/**", "reason": "legacy"},
                                  {"pattern": "r_objects/**", "reason": "legacy objects"}])
    for command in ("check", "report"):
        found, _ = _r_found(monkeypatch, capsys, command, root)
        assert ("script_structure", "scripts/load.R") not in found, command
        assert ("artifact_placement", "r_objects/d.rds") not in found, command
        assert {("script_structure", "renv.lock"), ("script_structure", ".gitignore"),
                ("artifact_placement", "results.rds")} <= found, command


def test_the_artifact_findings_honour_the_scope(tmp_path, monkeypatch, capsys):
    """With a scope that leaves r_objects/ out, its artifact is not reported (check r_objects/d.rds passes it too),
    while an artifact in scope and the project requirements stay. Mutant: the scope test left out of the filter"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "r_objects").mkdir()
    (root / "r_objects" / "d.rds").write_text("rds\n", encoding="utf-8")
    _with_rules(root, scope=["R/**", "run.R", "scripts/**", "results.rds"])
    found, _ = _r_found(monkeypatch, capsys, "check", root)
    assert ("artifact_placement", "r_objects/d.rds") not in found
    assert {("artifact_placement", "results.rds"), ("script_structure", "renv.lock")} <= found


def test_the_artifact_findings_honour_the_ignore_patterns(tmp_path, monkeypatch, capsys):
    """An artifact under a directory the enforcement ignore_patterns name is not reported by check <dir> and report,
    as check r_objects/d.rds passes it, while an artifact outside it and the project requirements stay (decisions
    Addendum 11, D1). Mutant (round 2 G8): `or self._checker._should_ignore(file_path)` dropped from
    Headrace.left_out"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "r_objects").mkdir()
    (root / "r_objects" / "d.rds").write_text("rds\n", encoding="utf-8")
    (root / ".headrace" / "enforcement.json").write_text(
        json.dumps({"enforcement": {"ignore_patterns": ["r_objects/**"]}}), encoding="utf-8")
    for command in ("check", "report"):
        found, _ = _r_found(monkeypatch, capsys, command, root)
        assert ("artifact_placement", "r_objects/d.rds") not in found, command
        assert {("script_structure", "renv.lock"), ("script_structure", ".gitignore"),
                ("artifact_placement", "results.rds")} <= found, command


def test_rules_check_counts_an_artifact_an_exemption_matches(tmp_path):
    """An exemption that matches an artifact of the r section (or a project file) is in effect, so rules check does
    not warn that it matches no scanned file; one that matches nothing still warns. Mutant: the artifacts left out
    of the files the exemptions are matched against"""
    from headrace.cli_rules import lint_rules
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "r_objects").mkdir()
    (root / "r_objects" / "d.rds").write_text("rds\n", encoding="utf-8")
    _with_rules(root, exemptions=[{"pattern": "r_objects/**", "reason": "legacy objects"},
                                  {"pattern": "nothing/**", "reason": "none"}])
    messages = [finding["message"] for finding in lint_rules(root)]
    assert not any("exemption 'r_objects/**' matches no scanned file" in message for message in messages), messages
    assert ("exemptions[].pattern 'nothing/**' names nothing in the project: nothing is not in the "
            "project") in messages, messages


def test_the_report_counts_the_project_files_apart(tmp_path, monkeypatch, capsys):
    """report on the broken r_pipeline project: total_files stays the count of scanned source files, failed_files
    counts the source files that do not pass (never more than total_files), and the findings on files no check
    reads (renv.lock, .gitignore, the artifact) are counted under project_findings; the files list keeps every
    result; the Markdown verdict names the source files and the project findings apart (decisions Addendum 11, D2).
    Mutants: failed_files over every result; project_findings left out; the verdict listing the project files as
    files"""
    from headrace.cli import main
    root = _templated(tmp_path, "r_pipeline", "broken")
    _, data = _r_found(monkeypatch, capsys, "report", root)
    summary = data["summary"]
    assert summary["total_files"] == 3
    failing = {entry["file"] for entry in data["files"] if not entry["go_ahead"]}
    assert failing == {"scripts/load.R", "renv.lock", ".gitignore"}
    assert summary["failed_files"] == 1 <= summary["total_files"]
    assert summary["project_findings"] == 3
    assert summary["go_ahead"] is False
    monkeypatch.setattr(sys, "argv", ["headrace", "report", str(root), "--format", "markdown"])
    main()
    markdown = capsys.readouterr().out
    assert "- **Files**: 3" in markdown
    assert ("- **Verdict**: ❌ 1 file does not pass: scripts/load.R; 3 project findings "
            "(renv.lock, .gitignore, results.rds)") in markdown


def test_a_report_whose_only_failures_are_project_findings_does_not_pass(tmp_path, monkeypatch, capsys):
    """The broken r_pipeline project without scripts/load.R: no source file fails, and the three project findings
    alone make the report's go_ahead false, with a verdict that names them and no file (decisions Addendum 11, D2).
    Mutant (round 2 G9): the summary's go_ahead taken from the failed source files only (`not failed`)"""
    from headrace.cli import main
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "scripts" / "load.R").unlink()
    _, data = _r_found(monkeypatch, capsys, "report", root)
    summary = data["summary"]
    assert (summary["go_ahead"], summary["failed_files"], summary["project_findings"]) == (False, 0, 3)
    monkeypatch.setattr(sys, "argv", ["headrace", "report", str(root), "--format", "markdown"])
    main()
    markdown = capsys.readouterr().out
    verdict = next(line for line in markdown.splitlines() if line.startswith("- **Verdict**:"))
    assert verdict == "- **Verdict**: ❌ 3 project findings (renv.lock, .gitignore, results.rds)"


def test_a_report_without_project_findings_keeps_its_summary(tmp_path, monkeypatch, capsys):
    """A project without r findings has no project_findings key and the verdict of earlier releases. Mutant: the key
    written as 0 for every report"""
    root = _templated(tmp_path, "r_pipeline", "conforming")
    _, data = _r_found(monkeypatch, capsys, "report", root)
    assert "project_findings" not in data["summary"]


def test_an_artifact_whose_finding_severity_filters_out_is_no_result(tmp_path, monkeypatch, capsys):
    """check <dir> --severity error: the misplaced artifact, whose only finding is a warning, is not listed among the
    files nor counted in the summary (decisions Addendum 11, D4); the summary counts the source files and names the
    project findings apart (end-to-end campaign 1, P-017). Mutant: every added result kept"""
    root = _templated(tmp_path, "r_pipeline", "broken")
    _, out = _check(monkeypatch, capsys, str(root), "--severity", "error", "--format", "json")
    data = json.loads(out)
    files = {entry["file"] for entry in data["files"]}
    assert "results.rds" not in files and {"renv.lock", ".gitignore", "scripts/load.R"} <= files
    assert f"of {len(files - {'renv.lock', '.gitignore'})} files" in data["summary"]
    assert "2 project findings (renv.lock (missing), .gitignore (missing))" in data["summary"]
    assert "results.rds" not in data["summary"] and data["project_findings"] == 2


def test_an_artifact_only_directory_says_what_was_shown(tmp_path, monkeypatch, capsys):
    """check of a directory that holds only a misplaced artifact shows its finding without the warning that nothing
    was checked; a directory with nothing at all keeps that warning (decisions Addendum 11, D4). Mutant: the
    warning given before the project findings are known"""
    from headrace.cli import main
    root = _templated(tmp_path, "r_pipeline", "broken")
    (root / "r_objects").mkdir()
    (root / "r_objects" / "d.rds").write_text("rds\n", encoding="utf-8")
    (root / "empty").mkdir()
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root / "r_objects")])
    main()
    captured = capsys.readouterr()
    assert "[artifact_placement] (r_objects/d.rds)" in captured.out
    assert "nothing was checked" not in captured.err
    monkeypatch.setattr(sys, "argv", ["headrace", "check", str(root / "empty")])
    main()
    assert "nothing was checked" in capsys.readouterr().err


def test_init_project_accepts_a_string_root(tmp_path, capsys):
    """init_project(root) takes a string path as docs/API.md writes it, like the other API entry points (decisions
    Addendum 11, D6). Mutant: root used as given (TypeError on str / str)"""
    from headrace.cli_commands import init_project
    (tmp_path / "renv.lock").write_text("{}\n", encoding="utf-8")
    (tmp_path / "run.R").write_text("x <- 1\n", encoding="utf-8")
    assert init_project(str(tmp_path), template="r_targets") == 0
    assert (tmp_path / ".headrace" / "rules.yaml").is_file()
    assert init_project(str(tmp_path), template="nope", force=True) == 2


R_HEADER_ROW = "#   r              optional: the R structure checks, written by headrace init --template (CONFIG.md, section 14)"
VARIABLES_ROW = "#   naming         naming styles for files, classes, functions, variables (R) and constants (CONFIG.md, " \
                "section 3)"


def test_the_template_header_describes_the_r_section_and_variables(tmp_path):
    """The rules file init --template r_package writes describes the r section and the variables key it holds, with
    the template named in the header's second line; a Python project's header stays the earlier text byte for
    byte (decisions Addendum 11, D7). Mutants: the r row left out; the rows added to every header"""
    from headrace.cli_init import RULES_YAML_HEADER, _init_rules_text
    root = _templated(tmp_path / "pkg", "r_package", "conforming")
    text = _init_rules_text(root, "r_package")
    assert R_HEADER_ROW in text.splitlines() and VARIABLES_ROW in text.splitlines()
    assert text.splitlines()[1].startswith("# Template: r_package (headrace init --template r_package)")
    (tmp_path / "py").mkdir()
    (tmp_path / "py" / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert _init_rules_text(tmp_path / "py").startswith(RULES_YAML_HEADER + "\n")


def test_rules_check_warns_an_unknown_r_key_and_exits_0(tmp_path, monkeypatch, capsys):
    """An unknown key of the r section is a warning of rules check, as an unknown key of any other section is, so
    the command exits 0; a wrong value stays an error, exit 1 (decisions Addendum 11, D8), the refusal of the rules
    file now (design K1, line A1). Mutant: every loader
    message an error"""
    from headrace.cli import main
    rules = tmp_path / ".headrace" / "rules.yaml"
    rules.parent.mkdir()
    (tmp_path / "run.R").write_text("x <- 1\n", encoding="utf-8")
    rules.write_text("naming: {funcs: snake_case}\nr:\n  entry_point: [run.R]\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", str(tmp_path)])
    assert main() == 0
    out = capsys.readouterr().out
    assert "warning: rules file .headrace/rules.yaml: r.entry_point is not a key of the r section, ignored" in out
    rules.write_text("r:\n  targets_file: maybe\n", encoding="utf-8")
    assert main() == 1
    assert ("error: rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml "
            "(r.targets_file at line 2 is 'maybe'; a right value is true or false)") in capsys.readouterr().out
