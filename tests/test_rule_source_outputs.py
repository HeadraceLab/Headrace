"""The rule of each finding in the ten outputs for a person (design-finding-source section 1, test 10, in the one
written form of the lead's ruling S4): `Rule: <id> (<source>)` on a line of check's text after the finding's
Suggestion line, a last column Rule in check's Markdown and in the HTML report, and ` [rule: <id> (<source>)]` at the
end of the message's line in the Markdown report and in pre-commit, which prints no more lines than without it."""
import html

from conformance.result_calls import DIRECTORY, ONE_FILE
from headrace.config_sources import rule_pair

RULES = "layers: []\nnaming:\n  classes: PascalCase\nlanguages:\n  python:\n    naming:\n      functions: camelCase\n"
CODE = "def do_thing(text):\n    return text\n\n\nclass bad_name:\n    pass\n"
PAIRS = ("naming.functions (.headrace/rules.yaml: languages.python)", "naming.classes (.headrace/rules.yaml)")
MESSAGES = ("function name 'do_thing' does not follow the naming convention",
            "class name 'bad_name' does not follow the naming convention")


def _project(tmp_path):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(RULES, encoding="utf-8")
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "a.py").write_text(CODE, encoding="utf-8")
    return tmp_path


def _output(tmp_path, entry, scope):
    root = _project(tmp_path / f"{scope}-{entry}")
    return ONE_FILE[entry](root, "src/a.py", CODE) if scope == "file" else DIRECTORY[entry](root)


def test_the_one_function_writes_the_pair():
    class Finding:
        pass
    finding = Finding()
    assert rule_pair(finding) == ""
    finding.rule_id, finding.rule_source = "naming.functions", "built-in defaults"
    assert rule_pair(finding) == "naming.functions (built-in defaults)"


def test_check_text_gives_a_rule_line_after_the_suggestion_line(tmp_path):
    for scope in ("file", "directory"):
        lines = _output(tmp_path, "cli.check.text", scope).splitlines()
        for message, pair in zip(MESSAGES, PAIRS):
            index = next(i for i, line in enumerate(lines) if line.endswith(message))
            assert lines[index + 1].lstrip().startswith("Suggestion: "), scope
            assert lines[index + 2] == f"     Rule: {pair}", scope


def test_check_markdown_gives_a_last_column_rule(tmp_path):
    for scope in ("file", "directory"):
        lines = _output(tmp_path, "cli.check.markdown", scope).splitlines()
        assert "| Type | Severity | Description | Location | Rule |" in lines, scope
        for message, pair in zip(MESSAGES, PAIRS):
            row = next(line for line in lines if message in line)
            assert row.endswith(f"| {pair} |"), scope


def test_the_html_report_gives_a_last_column_rule(tmp_path):
    for scope in ("file", "directory"):
        page = _output(tmp_path, "cli.report.html", scope)
        assert "<th>Line</th>\n            <th>Rule</th>" in page, scope
        for pair in PAIRS:
            assert f"<td>{html.escape(pair)}</td>" in page, scope


def test_the_markdown_report_ends_each_finding_line_with_the_rule(tmp_path):
    for scope in ("file", "directory"):
        lines = _output(tmp_path, "cli.report.markdown", scope).splitlines()
        for message, pair in zip(MESSAGES, PAIRS):
            assert any(line.endswith(f"{message} [rule: {pair}]") for line in lines), scope


def test_pre_commit_ends_each_finding_line_with_the_rule_and_adds_no_line(tmp_path):
    for entry in ("cli.pre-commit", "cli.pre-commit.worktree"):
        lines = _output(tmp_path, entry, "file").splitlines()
        for message, pair in zip(MESSAGES, PAIRS):
            assert any(line.endswith(f"- {message} [rule: {pair}]") for line in lines), entry
        assert not any(line.strip().startswith(("Rule:", "[rule:")) for line in lines), entry
        assert sum("[rule: " in line for line in lines) == len(MESSAGES), entry
