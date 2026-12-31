"""rules check on the second opinion (design 1.5 row 1): one line that names the command of the rules and says that
external commands are not enabled for the project on this host; a warning with required: true. rules check never runs
a program."""
import yaml

from headrace.config_lint import lint_rules

COMMAND = ["tools/second-opinion", "--strict"]


def _project(tmp_path, rules):
    (tmp_path / ".headrace").mkdir(exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    (tmp_path / "src").mkdir(exist_ok=True)
    (tmp_path / "src" / "a.py").write_text("def fine_value():\n    return 1\n", encoding="utf-8")
    return tmp_path



NOT_RUN = ("second_opinion: the rules name the command tools/second-opinion --strict ('reviewer'); external commands "
           "are not enabled for this project on this host, so it is not run")


def test_rules_check_gives_the_line_of_a_command_that_is_not_enabled(tmp_path):
    found = lint_rules(_project(tmp_path, {"second_opinion": {"command": COMMAND, "name": "reviewer"}}))
    assert [item["level"] for item in found if item["message"] == NOT_RUN] == ["info"]


def test_with_required_the_line_is_a_warning_and_says_that_no_file_passes(tmp_path):
    rules = {"second_opinion": {"command": COMMAND, "name": "reviewer", "required": True}}
    found = lint_rules(_project(tmp_path, rules))
    line = NOT_RUN + " and no file passes until it is"
    assert [item["level"] for item in found if item["message"] == line] == ["warning"]
    assert not [item for item in found if item["message"] == NOT_RUN]


def test_the_line_shows_an_argument_with_blanks_as_one(tmp_path):
    found = lint_rules(_project(tmp_path, {"second_opinion": {"command": ["tools/so", "two words", "a;b"]}}))
    assert [item for item in found if "the rules name the command tools/so 'two words' 'a;b' ('so')" in item["message"]]


def test_rules_check_starts_no_program(tmp_path, monkeypatch):
    """Not the command of the rules, nor any other: every way of starting a process fails the test"""
    import subprocess

    def refuse(*args, **kwargs):
        raise AssertionError(f"rules check started a process: {args!r}")
    project = _project(tmp_path, {"second_opinion": {"command": COMMAND, "required": True}})
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    assert lint_rules(project)


def test_a_project_without_the_section_gets_no_line(tmp_path):
    found = lint_rules(_project(tmp_path, {"size": {"max_file_lines": 40}}))
    assert not [item for item in found if "second_opinion" in item["message"] or "second opinion" in item["message"]]
