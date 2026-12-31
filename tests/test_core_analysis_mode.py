"""Step 5b of the design of the result of a check (section 4.7, the designer's Part B 10): the analysis mode of a file
as a field of the result. analysis_mode is "ast" (Python's parser read the file), "own" (Headrace's own reader alone: R
always, and a language with a grammar when tree-sitter did not read the file) or "own+tree-sitter", decided per file
from the language table's reader and the measurement that gives the function length note, so the two cannot
disagree; a result for which no check ran, and a file or path error, has none. The structured answers of the check
(CheckResult, EnforcementResult, check --format json and sarif, the MCP check tools) carry it appended."""
from pathlib import Path

import pytest

from conformance.language_samples import RULES, SAMPLES
from conformance.tool_calls import call
from headrace import Headrace, tree_sitter_parser
from headrace.enforcement import EnforcementLayer
from headrace.skip_notes import FUNCTION_LENGTH_SKIPS
from headrace.ts_worker import TIMED_OUT, TreeSitterFailure

TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()
with_tree_sitter = pytest.mark.skipif(not TREE_SITTER, reason="the tree-sitter extra is not installed")
JS_FUNCTION = "export function load(a) {\n  return a + 1;\n}\n"
JS_NO_FUNCTION = "export const LIMIT = 3;\nexport { LIMIT as MAX };\n"
# The function length notes that say tree-sitter did not read the file (every reason but UNREADABLE)
NOT_MEASURED_NOTES = {note for notes in FUNCTION_LENGTH_SKIPS.values() for reason, note in notes.items()
                      if reason != tree_sitter_parser.UNREADABLE}
INSTALL_NOTE = "function length for JavaScript/TypeScript (install the tree-sitter extra"


class NoTreeSitter:
    """Stands in for a tree-sitter parser that is not installed"""

    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False


@pytest.fixture
def no_tree_sitter(monkeypatch):
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", NoTreeSitter())


def write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def python_project(tmp_path):
    return Headrace(str(write(tmp_path, {"pyproject.toml": "", "src/a.py": "def f():\n    return 1\n",
                                       "README.md": "# r\n"})))


def js_project(tmp_path, extra=None):
    return Headrace(str(write(tmp_path, {"package.json": '{"name": "app"}\n', "src/a.js": JS_FUNCTION,
                                       "src/consts.js": JS_NO_FUNCTION, **(extra or {})})))


def sample_project(tmp_path, language):
    sample = SAMPLES[language]
    write(tmp_path, sample["files"])
    write(tmp_path, {".headrace/rules.yaml": RULES.format(language=language, views=sample["views"],
                                                        repositories=sample["repositories"])})
    return Headrace(str(tmp_path)), sample["subject"], sample["files"][sample["subject"]]


# ---------- The value ----------

def test_a_python_file_is_read_by_ast(tmp_path):
    guard = python_project(tmp_path)
    assert guard.check_file("src/a.py").analysis_mode == "ast"
    assert guard.check_new_code("src/b.py", "x = 1\n").analysis_mode == "ast"


def test_a_python_file_that_does_not_parse_is_still_read_by_ast(tmp_path):
    """A check ran (the parse error is its finding): Python's parser read the file"""
    guard = python_project(tmp_path)
    assert guard.check_new_code("src/b.py", "def f(:\n").analysis_mode == "ast"


def test_an_r_file_is_read_by_the_own_reader_with_or_without_tree_sitter(tmp_path):
    guard, rel, code = sample_project(tmp_path, "r")
    assert guard.check_file(rel).analysis_mode == "own"


def test_no_mode_for_a_file_no_check_ran_for_or_a_path_error(tmp_path):
    guard = python_project(tmp_path)
    assert guard.check_file("README.md").analysis_mode is None
    assert guard.check_file("missing.py").analysis_mode is None
    assert guard.check_new_code("../outside.py", "x = 1\n").analysis_mode is None


def test_without_tree_sitter_a_js_file_is_read_by_the_own_reader_beside_its_install_note(tmp_path, no_tree_sitter):
    guard = js_project(tmp_path)
    result = guard.check_file("src/a.js")
    assert result.analysis_mode == "own"
    assert any(str(note).startswith(INSTALL_NOTE) for note in result.skipped_checks)
    assert guard.check_file("src/consts.js").analysis_mode == "own"


@with_tree_sitter
def test_with_tree_sitter_a_js_file_is_read_by_the_own_reader_and_tree_sitter(tmp_path):
    guard = js_project(tmp_path)
    result = guard.check_file("src/a.js")
    assert result.analysis_mode == "own+tree-sitter"
    assert not any("function length" in str(note) for note in result.skipped_checks)


@with_tree_sitter
def test_a_file_without_a_function_answers_whether_tree_sitter_can_read_it(tmp_path, monkeypatch):
    """The scanner hands a file with no function to no grammar; its mode is own+tree-sitter when tree-sitter can read
    it (function_lengths_unavailable gives no reason), own otherwise (here: over the size limit)"""
    guard = js_project(tmp_path)
    assert guard.check_file("src/consts.js").analysis_mode == "own+tree-sitter"
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")
    assert guard.check_file("src/consts.js").analysis_mode == "own"


@with_tree_sitter
def test_a_file_over_the_size_limit_is_read_by_the_own_reader_beside_its_note(tmp_path, monkeypatch):
    monkeypatch.setenv("HEADRACE_TREE_SITTER_MAX_KB", "0.01")
    result = js_project(tmp_path).check_file("src/a.js")
    assert result.analysis_mode == "own"
    assert any("HEADRACE_TREE_SITTER_MAX_KB" in str(note) for note in result.skipped_checks)


@with_tree_sitter
def test_a_file_tree_sitter_timed_out_on_is_read_by_the_own_reader(tmp_path, monkeypatch):
    def timed_out(file_path, content):
        raise TreeSitterFailure(TIMED_OUT, counted=False)

    guard = js_project(tmp_path)
    monkeypatch.setattr(tree_sitter_parser.get_tree_sitter_parser(), "parse_file", timed_out)
    result = guard.check_new_code("src/b.js", JS_FUNCTION)
    assert result.analysis_mode == "own"
    assert any("function length" in str(note) for note in result.skipped_checks)


@with_tree_sitter
def test_a_file_tree_sitter_read_but_for_some_functions_is_read_by_the_own_reader_and_tree_sitter(tmp_path):
    """Reason UNREADABLE: tree-sitter read the file and measured its other functions; the note counts the functions
    it could not read, and the mode stays own+tree-sitter (a reading of 4.7: the grammar measured the functions)"""
    from _php_sizes import PHP_FILE, TWO_ERROR_LINES, _guard
    result = _guard(tmp_path).check_new_code(PHP_FILE, TWO_ERROR_LINES)
    assert any("tree-sitter could not read 1 function" in str(note) for note in result.skipped_checks)
    assert result.analysis_mode == "own+tree-sitter"


@pytest.mark.parametrize("parser", ["environment", "none"])
def test_the_mode_and_the_function_length_note_agree_in_every_sample(tmp_path, monkeypatch, parser):
    """Of a language with a grammar: own exactly when the function length note says tree-sitter did not measure
    the file (but for the reason that it could not read some functions, which it read the file for)"""
    for language in ("javascript", "typescript", "go", "java", "kotlin", "rust", "php", "csharp", "swift", "cpp"):
        guard, rel, _ = sample_project(tmp_path / language, language)  # with the parser of the environment
        result = guard.check_file(rel)
        notes = [str(note) for note in result.skipped_checks if str(note) in NOT_MEASURED_NOTES
                 or "extra is installed, but its" in str(note)]
        assert result.analysis_mode == ("own" if notes else "own+tree-sitter"), (language, notes)


# ---------- The enforcement results ----------

def test_the_enforcement_results_carry_the_mode(tmp_path):
    guard = python_project(tmp_path)
    layer = EnforcementLayer(str(tmp_path), guard=guard)
    assert layer.check_before_write("src/b.py", "x = 1\n").analysis_mode == "ast"
    assert layer.check_after_write("src/a.py").analysis_mode == "ast"
    assert layer.check_before_write("notes.md", "# x\n").analysis_mode is None


# ---------- The structured answers ----------

def run_cli(root: Path, monkeypatch, capsys, *argv):
    import sys
    from headrace import cli
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", *argv])
    code = cli.main()
    return code, capsys.readouterr().out


def json_of(root, monkeypatch, capsys, *argv):
    import json
    return json.loads(run_cli(root, monkeypatch, capsys, *argv)[1])


@pytest.mark.parametrize("tool,args", [("check_file", {"file_path": "src/a.py"}),
                                       ("check_new_code", {"file_path": "src/a.py", "code": "x = 1\n"}),
                                       ("pre_flight_check", {"file_path": "src/a.py", "code": "x = 1\n"}),
                                       ("enforcement_check", {"file_path": "src/a.py", "content": "x = 1\n"})])
def test_the_mcp_check_tools_append_the_mode(tmp_path, tool, args):
    import json
    answer = json.loads(call(python_project(tmp_path), tool, args)[0]["result"]["content"][0]["text"])
    assert list(answer)[-1] == "analysis_mode" and answer["analysis_mode"] == "ast"
    not_checked = json.loads(call(python_project(tmp_path), tool, {**args, "file_path": "README.md"})[0]
                             ["result"]["content"][0]["text"])
    assert "analysis_mode" not in not_checked


def test_check_json_of_a_file_appends_the_mode_and_sarif_carries_it_as_a_property(tmp_path, monkeypatch, capsys):
    python_project(tmp_path)
    answer = json_of(tmp_path, monkeypatch, capsys, "check", "src/a.py", "--format", "json")
    assert list(answer)[-1] == "analysis_mode" and answer["analysis_mode"] == "ast"
    log = json_of(tmp_path, monkeypatch, capsys, "check", "src/a.py", "--format", "sarif")
    assert log["runs"][0]["invocations"][0]["properties"]["analysis_mode"] == "ast"
    assert "analysis_mode" not in json_of(tmp_path, monkeypatch, capsys, "check", "README.md", "--format", "json")


def test_check_json_of_a_directory_gives_each_file_s_mode_and_the_files_per_mode(tmp_path, monkeypatch, capsys,
                                                                                 no_tree_sitter):
    write(tmp_path, {"pyproject.toml": "", "src/a.py": "x = 1\n", "web/a.js": JS_FUNCTION, "web/b.js": JS_FUNCTION,
                     "web/data.R": "load_data <- function() 1\n"})
    answer = json_of(tmp_path, monkeypatch, capsys, "check", ".", "--format", "json")
    modes = {entry["file"]: entry.get("analysis_mode") for entry in answer["files"]}
    assert all(list(entry)[-1] == "analysis_mode" for entry in answer["files"] if entry["file"] in modes)
    keys = list(answer)
    assert keys[keys.index("files_not_checked") + 1] == "analysis_modes"
    assert answer["analysis_modes"] == {mode: list(modes.values()).count(mode) for mode in ("own", "ast")
                                        if mode in modes.values()}
    assert modes["src/a.py"] == "ast" and modes["web/a.js"] == "own"
    log = json_of(tmp_path, monkeypatch, capsys, "check", ".", "--format", "sarif")
    assert log["runs"][0]["invocations"][0]["properties"]["analysis_modes"] == answer["analysis_modes"]


def test_a_directory_with_no_checked_file_counts_no_mode(tmp_path, monkeypatch, capsys):
    python_project(tmp_path)
    write(tmp_path, {"docs/x.md": "# x\n", "docs/y.py": "x = 1\n", ".headrace/rules.yaml": "scope: [src/**]\n"})
    assert json_of(tmp_path, monkeypatch, capsys, "check", "docs", "--format", "json")["analysis_modes"] == {}


# ---------- The line for a person (answer 7 A) ----------

def text_lines(root, monkeypatch, capsys, *argv):
    return run_cli(root, monkeypatch, capsys, "check", *argv)[1].split("\n")


def test_a_python_project_never_sees_the_analysis_line(tmp_path, monkeypatch, capsys, no_tree_sitter):
    python_project(tmp_path)
    for target in ("src/a.py", "."):
        assert not any(line.startswith("Analysis:") for line in text_lines(tmp_path, monkeypatch, capsys, target))


def test_an_r_file_read_by_its_own_reader_gets_no_analysis_line(tmp_path, monkeypatch, capsys, no_tree_sitter):
    _, rel, _ = sample_project(tmp_path, "r")
    assert not any(line.startswith("Analysis:") for line in text_lines(tmp_path, monkeypatch, capsys, rel))


def test_a_file_of_a_language_with_a_grammar_read_by_the_own_reader_gets_the_line_after_the_thresholds(
        tmp_path, monkeypatch, capsys, no_tree_sitter):
    js_project(tmp_path)
    lines = text_lines(tmp_path, monkeypatch, capsys, "src/a.js")
    at = next(i for i, line in enumerate(lines) if line.startswith("Thresholds:"))
    assert lines[at + 1] == "Analysis: own reader"
    assert sum(line.startswith("Analysis:") for line in lines) == 1


@with_tree_sitter
def test_a_file_tree_sitter_read_gets_no_analysis_line(tmp_path, monkeypatch, capsys):
    js_project(tmp_path)
    for target in ("src/a.js", "."):
        assert not any(line.startswith("Analysis:") for line in text_lines(tmp_path, monkeypatch, capsys, target))


def test_check_dir_prints_the_files_per_mode_when_a_file_is_read_by_the_own_reader_alone(tmp_path, monkeypatch, capsys,
                                                                                         no_tree_sitter):
    write(tmp_path, {"pyproject.toml": "", "src/a.py": "x = 1\n", "web/a.js": JS_FUNCTION, "web/b.js": JS_FUNCTION})
    lines = text_lines(tmp_path, monkeypatch, capsys, ".")
    at = max(i for i, line in enumerate(lines) if line.startswith("Thresholds"))
    assert lines[at + 1] == "Analysis: own reader 2 files, ast 1 file"


def test_the_line_s_function_names_the_counts_in_the_words_of_the_table():
    from headrace.core_analysis_mode import analysis_line
    files = [("a.ts", "own+tree-sitter")] * 12 + [("b.tsx", "own")] * 3
    assert analysis_line(files, counted=True) == "Analysis: own reader and tree-sitter 12 files, own reader 3 files"
    assert analysis_line([("b.tsx", "own")]) == "Analysis: own reader"
    assert analysis_line([("a.py", "ast"), ("R/x.R", "own"), ("a.ts", "own+tree-sitter")], counted=True) is None
    assert analysis_line([("README.md", None)]) is None


# ---------- The second silence of AZL-31, pinned with the mode (the designer's "for your information" item) ----------

def _before_first_function(code: str, line: str) -> str:
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "unction" in text)
    return "\n".join(lines[:at] + [line] + lines[at:])


def test_a_tsx_and_a_jsx_file_whose_code_does_not_close_answer_own_and_are_counted(tmp_path, monkeypatch, capsys,
                                                                                   no_tree_sitter):
    """Without tree-sitter, a .tsx and a .jsx file that match a layer and whose code stops closing before their first
    function get no note that their code does not close, as today (the .ts copy gets them), and answer own at every
    entry point; the directory's analysis_modes counts them"""
    import json
    guard, rel, code = sample_project(tmp_path, "typescript")
    broken = _before_first_function(code, "/* never closed")
    assert any("does not close" in str(note) for note in guard.check_new_code(rel, broken).skipped_checks)
    layer = EnforcementLayer(str(tmp_path), guard=guard)
    for suffix in (".tsx", ".jsx"):
        target = rel.replace(".ts", suffix)
        write(tmp_path, {target: broken})
        guard = Headrace(str(tmp_path))
        result = guard.check_file(target)
        assert not any("does not close" in str(note) for note in result.skipped_checks), result.skipped_checks
        assert result.analysis_mode == "own"
        assert guard.check_new_code(target, broken).analysis_mode == "own"
        assert layer.check_before_write(target, broken).analysis_mode == "own"
        for tool, args in (("check_file", {"file_path": target}),
                           ("check_new_code", {"file_path": target, "code": broken}),
                           ("pre_flight_check", {"file_path": target, "code": broken}),
                           ("enforcement_check", {"file_path": target, "content": broken})):
            answer = json.loads(call(guard, tool, args)[0]["result"]["content"][0]["text"])
            assert answer["analysis_mode"] == "own", tool
        assert json_of(tmp_path, monkeypatch, capsys, "check", target, "--format", "json")["analysis_mode"] == "own"
    answer = json_of(tmp_path, monkeypatch, capsys, "check", ".", "--format", "json")
    modes = {entry["file"]: entry.get("analysis_mode") for entry in answer["files"]}
    assert modes[rel.replace(".ts", ".tsx")] == modes[rel.replace(".ts", ".jsx")] == "own"
    assert answer["analysis_modes"]["own"] == list(modes.values()).count("own") >= 2


# ---------- check --base: a dependency-cycle finding joined into a file's result keeps its mode (review, item 1) ----------

def test_check_base_keeps_the_mode_of_a_file_whose_change_closes_a_cycle(tmp_path, monkeypatch, capsys):
    """cli_cycles.joined rebuilds the file's result with the commit-time cycle finding; the mode comes along, in the
    directory form (each entry of files and analysis_modes) and in the file form of check --base"""
    from cycle_commits import GIT_IDENTITY, committed
    for key, value in GIT_IDENTITY.items():
        monkeypatch.setenv(key, value)
    (tmp_path / "empty.gitconfig").write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "empty.gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    repo = committed(tmp_path / "repo", "python", {"alpha": [], "beta": ["alpha"]})
    (repo / "app" / "alpha.py").write_text("from . import beta\n", encoding="utf-8")
    answer = json_of(repo, monkeypatch, capsys, "check", ".", "--base", "HEAD", "--format", "json")
    entry = next(item for item in answer["files"] if item["file"] == "app/alpha.py")
    assert entry["score_points"]["dependency_cycle"] == 30
    assert entry["analysis_mode"] == "ast"
    assert answer["analysis_modes"] == {"ast": answer["files_checked"]} and answer["files_checked"] >= 1
    answer = json_of(repo, monkeypatch, capsys, "check", "app/alpha.py", "--base", "HEAD", "--format", "json")
    assert answer["score_points"]["dependency_cycle"] == 30 and answer["analysis_mode"] == "ast"


# ---------- Two known cases: own+tree-sitter while a declared function goes unmeasured, with no note ----------
# The lead's ruling of 2026-11-28: the mode names the readers that read the file; it does not say that every function
# was measured. Main leaves these two unmeasured without a note (README, Known limitations, and the JavaScript and
# Rust recognition paragraphs); each is pinned beside its neighbour, so that a later repair of either is noticed.

def _long_body(indent: str, count: int = 60) -> str:
    return "".join(f"{indent}let x{i} = {i};\n" for i in range(count))


@with_tree_sitter
def test_known_case_a_js_let_on_a_line_of_its_own_reads_as_own_and_tree_sitter_with_no_note(tmp_path):
    from headrace.checkers.duplication import declared_functions
    guard = js_project(tmp_path)
    split = "let\n  big = function () {\n" + _long_body("  ") + "  return 1;\n};\nexport { big };\n"
    assert declared_functions(split, "javascript") == [("big", 1)]
    result = guard.check_new_code("src/big.js", split)
    assert result.analysis_mode == "own+tree-sitter"
    assert "size" not in {v.type for v in result.violations}
    assert not any("function length" in str(note) for note in result.skipped_checks)
    # the neighbour: the same function with `let big` on one line is measured and too long
    assert "size" in {v.type for v in guard.check_new_code("src/big.js", split.replace("let\n  big", "let big", 1))
                      .violations}


@with_tree_sitter
def test_known_case_rust_functions_inside_cfg_if_read_as_own_and_tree_sitter_with_the_kind_s_note(tmp_path):
    """Since queue row KN-1 the function in a macro invocation is named as a kind function length does not measure"""
    from headrace.checkers.duplication import declared_functions
    guard = Headrace(str(write(tmp_path, {"Cargo.toml": '[package]\nname = "a"\nversion = "0.1.0"\n',
                                        "src/lib.rs": "pub fn a() -> i32 { 1 }\n"})))
    inside = ("cfg_if::cfg_if! {\n    if #[cfg(unix)] {\n        pub fn big() -> i32 {\n" + _long_body(" " * 12)
              + "            1\n        }\n    }\n}\n")
    assert declared_functions(inside, "rust") == [("big", 3)]
    result = guard.check_new_code("src/lib.rs", inside)
    assert result.analysis_mode == "own+tree-sitter"
    assert "size" not in {v.type for v in result.violations}
    assert [str(note) for note in result.skipped_checks if "function length" in str(note)] == [
        "function length for Rust (functions in macro invocations are not measured)"]
    plain = "pub fn big() -> i32 {\n" + _long_body("    ") + "    1\n}\n"
    assert "size" in {v.type for v in guard.check_new_code("src/lib.rs", plain).violations}
