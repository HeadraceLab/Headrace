"""rules check's warning on a level of nesting that nothing uses (headrace.config_lint_nesting; the designer's answer 24,
design design-nesting-and-detection section 1, the case of size.severity: {nesting: ...} with size.max_nesting set
nowhere, reply 8 item 7): one warning per place that sets the kind, none once any level sets a limit."""
from headrace.cli_rules import lint_rules

NOT_SET = "has no effect: size.max_nesting is not set"


def _project(tmp_path, rules):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("layers: []\n" + rules, encoding="utf-8")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    return tmp_path


def _warnings(root):
    return [f["message"] for f in lint_rules(root) if f["level"] == "warning" and NOT_SET in f["message"]]


def test_nesting_without_a_limit_is_a_warning_of_rules_check(tmp_path):
    root = _project(tmp_path, "size:\n  severity: {nesting: error}\n")
    assert _warnings(root) == [f"size.severity.nesting {NOT_SET}"]


def test_each_place_that_sets_the_kind_is_named(tmp_path):
    root = _project(tmp_path, "languages:\n  go:\n    size: {severity: {nesting: info}}\n"
                              "overrides:\n  - {pattern: 'a.py', severity: {nesting: error}}\n")
    assert _warnings(root) == [f"languages.go.size.severity.nesting {NOT_SET}",
                               f"overrides 'a.py': severity.nesting {NOT_SET}"]


def test_a_limit_at_any_level_silences_the_warning(tmp_path):
    for limit in ("size:\n  max_nesting: 4\n", "languages:\n  go:\n    size: {max_nesting: 4}\n",
                  "overrides:\n  - {pattern: 'b.py', max_nesting: 4}\n"):
        root = _project(tmp_path / str(len(limit)), "size:\n  severity: {nesting: error}\n" + limit
                        if not limit.startswith("size") else "size:\n  severity: {nesting: error}\n  max_nesting: 4\n")
        assert _warnings(root) == [], limit


def test_a_level_without_the_kind_gives_no_warning(tmp_path):
    assert _warnings(_project(tmp_path, "size:\n  severity: {function: error}\n")) == []


def test_a_family_file_is_named_as_the_other_lines_name_its_keys(tmp_path):
    root = _project(tmp_path, "language: [python, go]\n")
    (root / ".headrace" / "rules.go.yaml").write_text("size:\n  severity: {nesting: error}\n", encoding="utf-8")
    found = [f for f in lint_rules(root) if f["level"] == "warning" and NOT_SET in f["message"]]
    assert [(f["message"], f["file"]) for f in found] == [
        (f"rules file .headrace/rules.go.yaml: size.severity.nesting {NOT_SET}", ".headrace/rules.go.yaml")]
