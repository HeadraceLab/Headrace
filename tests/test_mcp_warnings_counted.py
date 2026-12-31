"""The warnings of the MCP scan answers are counted, the count key added first, and bounded (line N of design K6; the
designer's Ruled 13 of 2026-12-22, agreed: "One bound of 20 with a count stated first, for every project-level warning
in MCP scan answers, while command line and API stay complete"; rows N-44 and N-213).

Each MCP answer that has the scan's warnings (scan_project in both forms, analyze_architecture, suggest_refactoring,
dependency_report) lists the first 20 lines of the whole list, the line the tool adds itself included (the lead's ruling
of 2026-12-23: Ruled 13 is of the whole list). That line, of function lengths not measured, stands first, so that it
survives the bound (the designer's suggestion of 2026-12-24, Told 8). warnings_count, right after, is the number of every line
of the list, those left out included (after the folding of the warnings of several files of one kind); warnings_omitted,
when some are left out, says the place that gives every one of them, shown here."""
import pytest

CALLS = {"scan_project": {}, "scan_project.full": {"detail": "full"}, "analyze_architecture": {},
         "suggest_refactoring": {}, "dependency_report": {}}


def _project(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def _call_on(guard, row, **more):
    from headrace.tools import get_all_tools
    tool = next(tool for tool in get_all_tools() if tool.get_name() == row.partition(".")[0])
    return tool.execute_tool(guard, {**CALLS[row], **more})


def _call(root, row, language, **more):
    from headrace import Headrace
    return _call_on(Headrace(str(root), language=language), row, **more)


@pytest.mark.parametrize("row", sorted(CALLS))
@pytest.mark.parametrize("language", ["python", "go"])
def test_the_warnings_of_an_mcp_scan_answer_are_counted_right_after_them(tmp_path, row, language):
    """A Python project read as Go has a warning about the project (no file of the project language); read as
    Python, maybe none: in both the count follows the list and equals its length"""
    answer = _call(_project(tmp_path / "p", {"a.py": "def f():\n    return 1\n"}), row, language)
    keys = list(answer)
    assert keys[keys.index("warnings") + 1] == "warnings_count", keys
    assert answer["warnings_count"] == len(answer["warnings"])
    if language == "go" and row != "suggest_refactoring":  # suggest_refactoring gives the warnings of lengths only
        assert answer["warnings_count"] >= 1


def test_the_api_s_scan_results_have_no_count(tmp_path):
    """A pin (green on the base by intent): the scan results of the API stay as documented"""
    from headrace import Headrace
    found = Headrace(str(_project(tmp_path / "p", {"a.py": "x = 1\n"})), language="go").scan_project()
    assert isinstance(found.get("warnings"), list) and "warnings_count" not in found


R_PACKAGE = {"DESCRIPTION": "Package: p\nVersion: 0.1\n", "R/f.R": "f <- function() 1\n",
             "R/g.R": "g <- function() 2\n"}
# The place that gives every line left out, in words. Of the scan's tools: every warning of the scan, never "every one"
# of the lines the answer counts: the tool's own line (lengths not measured) is counted, and the scan does not hold it
SCAN = "Headrace.scan_project() of the Python API gives every warning of the scan"
REPORT = "Headrace.get_dependency_report(diagrams=()) of the Python API gives every one"


def _r_project(root, patterns):
    """N-44: an R package whose NAMESPACE holds this many patterns Headrace cannot read, one warning of the scan each
    (worked out: 64 KB gives 3 MB)"""
    lines = "".join(f'exportPattern("[a{index}")\n' for index in range(patterns))
    return _project(root, {**R_PACKAGE, "NAMESPACE": lines})


def _bound(count, *ways):
    """The sentence of the bound for a list of count lines: what the answer lists, what it leaves out, and the ways"""
    return "; ".join((f"warnings lists the first 20 of {count} warnings and leaves out the other {count - 20}", *ways))


def _whole(root, row, language, **more):
    """Every line of the list an answer bounds, in its order: the same call with a bound no list reaches"""
    import headrace.core_result_json as result_json
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(result_json, "SKIPS_SHOWN", 10 ** 6)
        return _call(root, row, language, **more)["warnings"]


def _api(root, language):
    """The two places the sentences name: the warnings of the API's scan results and those of its dependency report"""
    from headrace import Headrace
    guard = Headrace(str(root), language=language)
    return guard.scan_project()["warnings"], guard.get_dependency_report(diagrams=())["warnings"]


def _lengths_not_measured(monkeypatch):
    """The line about function lengths that are not measured, made as without the tree-sitter extra: it names Go for
    one file and Go and PHP for several, so that the line of a path is not the whole project's"""
    from headrace.skip_notes import UNMEASURED_FUNCTION_LENGTHS
    from headrace.tools import scan_tools
    lines = {1: UNMEASURED_FUNCTION_LENGTHS.format(labels="Go"),
             2: UNMEASURED_FUNCTION_LENGTHS.format(labels="Go and PHP")}
    monkeypatch.setattr(scan_tools, "unmeasured_lengths_warning", lambda files: lines.get(min(len(list(files)), 2), ""))
    return lines


def _warned(monkeypatch, warnings):
    """The scan with these warnings on the entries of these files ({path: warning}), as tree-sitter records its own"""
    from headrace.scanner import ProjectScanner
    original = ProjectScanner._parse_file

    def parsed(self, file_path, rel_path):
        info = original(self, file_path, rel_path)
        if rel_path in warnings:
            info.warning = warnings[rel_path]
        return info
    monkeypatch.setattr(ProjectScanner, "_parse_file", parsed)


@pytest.mark.parametrize("row", sorted(set(CALLS) - {"suggest_refactoring"}))
def test_the_warnings_of_an_mcp_scan_answer_are_bounded_and_the_place_named_gives_every_one(tmp_path, row):
    """The bound over the scan's warnings alone: the first 20 lines, the count of every line, and the sentence with the
    place that gives every line left out (shown here): the API's scan results, and for dependency_report the API's
    dependency report. suggest_refactoring gives the lines of lengths only: its own test below"""
    root = _r_project(tmp_path / "r", 30)
    answer, whole = _call(root, row, "r"), _whole(root, row, "r")
    keys = list(answer)
    assert keys[keys.index("warnings"):keys.index("warnings") + 3] == ["warnings", "warnings_count", "warnings_omitted"]
    assert len(whole) == 30 and answer["warnings"] == whole[:20] and answer["warnings_count"] == 30
    report = row.startswith("dependency_report")
    assert answer["warnings_omitted"] == _bound(30, REPORT if report else SCAN)
    assert set(whole[20:]) <= set(_api(root, "r")[1 if report else 0])


@pytest.mark.parametrize("row, more", [("scan_project", {}), ("scan_project", {"path": "R/f.R"}),
                                       ("scan_project.full", {}), ("scan_project.full", {"path": "R/f.R"}),
                                       ("analyze_architecture", {})])
def test_the_line_of_lengths_not_measured_stands_first_and_survives_the_bound(tmp_path, monkeypatch, row, more):
    """The designer's suggestion of 2026-12-24 (Told 8: "move that line to the front of the list so it survives the bound"):
    30 warnings of the scan and the line the tool adds itself, which stands first. The lines left out are the scan's
    alone, and the place the sentence names gives each; it does not give the tool's line, and the sentence does not say
    that it does. With path the line is the path's in the summary and the whole project's in the full form"""
    lines = _lengths_not_measured(monkeypatch)
    root = _r_project(tmp_path / "r", 30)
    answer, whole = _call(root, row, "r", **more), _whole(root, row, "r", **more)
    line = lines[1 if more and row == "scan_project" else 2]
    assert whole == [line] + _api(root, "r")[0] and len(whole) == 31
    assert answer["warnings"] == whole[:20] and answer["warnings_count"] == 31
    assert answer["warnings_omitted"] == _bound(31, SCAN)


def test_one_line_past_the_bound_is_a_warning_of_the_scan_not_the_line_of_lengths(tmp_path, monkeypatch):
    """20 warnings of the scan and the tool's own line: 21 lines, of which the scan's last is left out"""
    lines = _lengths_not_measured(monkeypatch)
    root = _r_project(tmp_path / "r", 20)
    answer = _call(root, "scan_project.full", "r")
    assert answer["warnings"] == [lines[2]] + _api(root, "r")[0][:19] and answer["warnings_count"] == 21
    assert answer["warnings_omitted"] == _bound(21, SCAN)


def test_twenty_warnings_or_fewer_state_no_bound(tmp_path, monkeypatch):
    """The twin: 19 warnings of the scan and the tool's own line are listed whole, with no sentence"""
    lines = _lengths_not_measured(monkeypatch)
    answer = _call(_r_project(tmp_path / "r", 19), "scan_project.full", "r")
    assert len(answer["warnings"]) == answer["warnings_count"] == 20 and answer["warnings"][0] == lines[2]
    assert "warnings_omitted" not in answer


@pytest.mark.parametrize("more", [{}, {"path": "src"}])
def test_suggest_refactoring_bounds_its_lines_as_the_other_tools(tmp_path, monkeypatch, more):
    """Its lines are the line of lengths not measured, first, and the files' warnings of the scan, those of one kind
    folded into one line. The bound is lowered to 2 (no project gives more than 20 kinds of a file's warning): 4 lines
    of the scan and the tool's own, of which 3 of the scan are left out. The place named gives each file's line of the
    folded one"""
    import headrace.core_result_json as result_json
    lines = _lengths_not_measured(monkeypatch)
    words = {"src/a.py": "stopped at one", "src/b.py": "stopped at two", "src/c.py": "stopped at three",
             "src/d.py": "stopped at four", "src/e.py": "stopped at four"}
    _warned(monkeypatch, words)
    root = _project(tmp_path / "p", {path: "x = 1\n" for path in words})
    whole = _whole(root, "suggest_refactoring", "python", **more)
    assert whole == [lines[2], "src/a.py: stopped at one", "src/b.py: stopped at two", "src/c.py: stopped at three",
                     "2 files: stopped at four; the files: src/d.py, src/e.py"]
    monkeypatch.setattr(result_json, "SKIPS_SHOWN", 2)
    answer = _call(root, "suggest_refactoring", "python", **more)
    assert answer["warnings"] == whole[:2] and answer["warnings_count"] == 5
    assert answer["warnings_omitted"] == ("warnings lists the first 2 of 5 warnings and leaves out the other 3; "
                                          + SCAN)
    left = {f"{path}: {words[path]}" for path in ("src/b.py", "src/c.py", "src/d.py", "src/e.py")}
    assert left <= set(_api(root, "python")[0])


# The files of a Rust project that carry a warning of the scan each, of 21 kinds, so that none are folded
KINDS = {f"src/w{letter}.rs": f"stopped at the rule {letter}" for letter in "abcdefghijklmnopqrstu"}
# A use statement longer than the limit of a statement (20,000 characters): its file's edges are short, and its note is
# one of Headrace.edge_notes (tests/test_long_rust_statement_said.py)
LONG_USE = "use" + " " * 20100 + "crate::other::Thing;\n"


def _rust_project(root, long_files, others=()):
    names = [f"src/{name}.rs" for name in long_files]
    return _project(root, {"Cargo.toml": '[package]\nname = "p"\nversion = "0.1.0"\n', "src/lib.rs": "pub fn f() {}\n",
                           **{name: LONG_USE for name in names}, **{name: "pub fn g() {}\n" for name in others}})


@pytest.mark.parametrize("more", [{}, {"detail": "summary"}])
def test_a_note_of_a_cut_edge_past_the_bound_is_left_out_and_the_report_of_the_api_gives_it(tmp_path, monkeypatch,
                                                                                             more):
    """The lasting case: 21 warnings of the scan and ONE note of a cut edge. The note stands last, so it is left out of
    warnings; the dependency report of the API, which the sentence names, gives it, and the API's scan results do not;
    and it stays named in the key notes of the same answer, which keeps the designer's answer 9 (c) of 2026-12-20 true
    ("every output that reads the graph's edges gives one note")"""
    from headrace import Headrace
    from headrace.mcp_notes import with_notes
    _warned(monkeypatch, KINDS)
    root = _rust_project(tmp_path / "p", ["long"], KINDS)
    whole = _whole(root, "dependency_report", "rust", **more)
    guard = Headrace(str(root), language="rust")
    answer = with_notes("dependency_report", guard, _call_on(guard, "dependency_report", **more))
    [note] = guard.edge_notes
    assert len(whole) == 22 and whole[-1] == note and note.startswith("src/long.rs: ")
    assert answer["warnings"] == whole[:20] and answer["warnings_count"] == 22
    assert answer["warnings_omitted"] == _bound(22, REPORT)
    scan, report = _api(root, "rust")
    assert set(whole[20:]) <= set(report) and note not in scan
    assert answer["notes"].count(note) == 1


@pytest.mark.parametrize("more", [{}, {"detail": "summary"}])
def test_many_cut_edges_are_one_warning(tmp_path, more):
    """22 files, each with a use statement past the limit: one note that names some and ends "and N more" (ledger row
    N-258; the designer's answer 9 (c) of 2026-12-20 and his word of 2026-12-23), so the list has one line and no
    bound; every cut is in Headrace.edge_cut of the API. The case above is the one a note of the edges is left out"""
    from headrace import Headrace
    root = _rust_project(tmp_path / "p", [f"m{index:02d}" for index in range(22)])
    answer = _call(root, "dependency_report", "rust", **more)
    scan, report = _api(root, "rust")
    assert answer["warnings"] == ["dependency edges and the dependency cycles found on them: 22 files (src/m00.rs, src/m01.rs, "
                      "src/m02.rs, and 19 more) are cut (limits reached: rust statements 22), so an edge, and a cycle "
                      "through it, may be missing"]
    assert answer["warnings"] == report and answer["warnings_count"] == 1 and "warnings_omitted" not in answer
    assert not set(report) & set(scan)
    assert len(Headrace(str(root), language="rust").edge_cut["records"]) == 22


@pytest.mark.parametrize("more", [{}, {"detail": "summary"}])
def test_the_note_of_a_cut_glob_search_past_the_bound_is_left_out_and_the_report_of_the_api_gives_it(tmp_path, more,
                                                                                                     monkeypatch):
    """21 warnings of the scan and the note of a search through Rust glob uses cut at its limit, which stands last"""
    from headrace import Headrace, rust_globs
    from headrace.mcp_notes import with_notes
    from test_rust_glob_cut_named import _project as glob_project
    monkeypatch.setattr(rust_globs, "GLOB_SEARCH_BUDGET", 3)
    _warned(monkeypatch, KINDS)
    (tmp_path / "p").mkdir()
    root = _project(glob_project(tmp_path / "p"), {name: "pub fn g() {}\n" for name in KINDS})
    guard = Headrace(str(root), language="rust")
    answer = with_notes("dependency_report", guard, _call_on(guard, "dependency_report", **more))
    [note] = guard.edge_notes
    assert "glob uses" in note
    scan, report = _api(root, "rust")
    assert len(report) == 22 and report[-1] == note and note not in scan
    assert answer["warnings"] == report[:20] and answer["warnings_count"] == 22
    assert answer["warnings_omitted"] == _bound(22, REPORT) and answer["notes"].count(note) == 1


def test_a_list_whose_tool_hands_no_place_has_the_sentence_with_none():
    """A tool that says nothing of its list gets the count and the bound alone: never a place no test has shown (the
    check command, which gives no warning of the scan, or the API's scan results)"""
    from headrace.tools.scan_tools import with_warnings_count
    answer = with_warnings_count({"warnings": [f"line {index}" for index in range(25)], "last": 1})
    assert answer == {"warnings": [f"line {index}" for index in range(20)], "warnings_count": 25, "last": 1,
                      "warnings_omitted": "warnings lists the first 20 of 25 warnings and leaves out the other 5"}


@pytest.mark.parametrize("row", ["scan_project", "scan_project.full"])
def test_scan_project_does_not_ask_for_the_edges(tmp_path, monkeypatch, row):
    """Its list holds no note of the edges, so bounding it searches none (finding k6c2c-2). The first scan of a guard
    does, for the cycles of the size trend's snapshot, so the results are read before the search is watched; the twin,
    dependency_report, asks"""
    from headrace import Headrace, resolution
    guard = Headrace(str(_project(tmp_path / "p", {"a.py": "x = 1\n"})), language="python")
    assert guard.project_map
    asked, original = [], resolution.edge_cut_files

    def watched(*args, **kwargs):
        asked.append(args)
        return original(*args, **kwargs)
    monkeypatch.setattr(resolution, "edge_cut_files", watched)
    _call_on(guard, row)
    assert asked == []
    _call_on(guard, "dependency_report")
    assert asked


def test_a_list_within_the_bound_keeps_its_lines_and_their_order_and_the_api_has_no_bound(tmp_path, monkeypatch):
    """The tool's own line, then the 5 warnings of the scan in the scan's order, all listed; and the two lists of the
    API, 30 warnings long, are whole, with no count and no sentence"""
    from headrace import Headrace
    lines = _lengths_not_measured(monkeypatch)
    small = _r_project(tmp_path / "small", 5)
    scan, report = _api(small, "r")
    assert len(scan) == 5 and report == scan
    for row in ("scan_project", "scan_project.full", "analyze_architecture"):
        assert _call(small, row, "r")["warnings"] == [lines[2]] + scan, row
    assert _call(small, "dependency_report", "r")["warnings"] == report
    guard = Headrace(str(_r_project(tmp_path / "large", 30)), language="r")
    for found in (guard.scan_project(), guard.get_dependency_report(diagrams=())):
        assert len(found["warnings"]) == 30 and not {"warnings_count", "warnings_omitted"} & set(found)
