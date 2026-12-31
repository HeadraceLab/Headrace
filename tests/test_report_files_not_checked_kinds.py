"""report's Files count beside the files not checked (item 6 of stream tail-5, from the review of scope-empty): the
`Files:` line of the Markdown, the HTML Files paragraph and `total_files` of the JSON (its summary and its top level)
count the same set for every kind of file not checked: the files checked and each file not checked, whether it is
exempt, exempted by `enforcement.ignore_patterns` or outside the scope, alone, together, and when no file is checked."""
import json
import re

import pytest

from conformance.entry_calls import cli

CHECKED = ("src/app/core.py", "def run():\n    return 1\n")
EXEMPT = ("third_party/v.py", "X = 1\n")
IGNORED = ("gen/pat.py", "X = 1\n")
OUTSIDE = ("other/o.py", "X = 1\n")
EXEMPTIONS = "exemptions:\n  - pattern: third_party/**\n    reason: vendored\n"
IGNORE_PATTERNS = json.dumps({"enforcement": {"ignore_patterns": ["pat.py"]}})

# name -> (files, scope or None, ignore_patterns on, the kinds expected with their counts)
CASES = {
    "exempt": ((CHECKED, EXEMPT), None, False, {"exempt": 1}),
    "ignore_patterns": ((CHECKED, IGNORED), None, True, {"ignore_patterns": 1}),
    "outside": ((CHECKED, OUTSIDE), '["src/**"]', False, {"outside the scope": 1}),
    "all three": ((CHECKED, EXEMPT, IGNORED, OUTSIDE), '["src/**", "gen/**", "third_party/**"]', True,
                  {"exempt": 1, "ignore_patterns": 1, "outside the scope": 1}),
    "exempt only": ((EXEMPT,), None, False, {"exempt": 1}),
    "ignore_patterns only": ((IGNORED,), None, True, {"ignore_patterns": 1}),
    "outside only": ((OUTSIDE,), '["src/**"]', False, {"outside the scope": 1}),
    "not checked only": ((EXEMPT, IGNORED, OUTSIDE), '["gen/**", "third_party/**"]', True,
                         {"exempt": 1, "ignore_patterns": 1, "outside the scope": 1}),
}


def project(root, case):
    files, scope, ignore, _ = CASES[case]
    for rel, text in files:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    (root / ".headrace").mkdir()
    rules = (f"scope: {scope}\n" if scope else "") + (EXEMPTIONS if EXEMPT in files else "")
    if rules:
        (root / ".headrace" / "rules.yaml").write_text(rules, encoding="utf-8")
    if ignore:
        (root / ".headrace" / "enforcement.json").write_text(IGNORE_PATTERNS, encoding="utf-8")
    return root


@pytest.mark.parametrize("case", sorted(CASES))
def test_files_counts_every_file_not_checked_in_every_format(tmp_path, case):
    root = project(tmp_path / "proj", case)
    files, _, _, kinds = CASES[case]
    answer = json.loads(cli(root, "report", "--format", "json")[1])
    summary = answer["summary"]
    assert summary["files_not_checked"] == {"total": sum(kinds.values()), "by_kind": kinds}, summary
    assert (summary["total_files"], answer["total_files"]) == (len(files), len(files)), answer
    markdown = cli(root, "report")[1]
    assert re.findall(r"\*\*Files\*\*: (\d+)", markdown) == [str(len(files))], markdown
    html = cli(root, "report", "--format", "html")[1]
    assert re.findall(r"<strong>Files</strong>: (\d+)", html) == [str(len(files))], html
