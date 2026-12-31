"""The sentences of the documents that the designer's answers of 2026-12-03 ask for, each with a run of its example
(the pattern of CHANGELOG_CLAUSES in tests/test_core_function_shapes.py): entry 1 (equal stems in different
directories), reading 15 (a pattern appended over a shared list can give a test file to a longer stem), reading 14
(an empty append adds nothing) and reading 19 (a family's file that cannot be loaded, and the scope). A row holds the
document, the words it must hold, and the run that shows them true."""
import json
import pathlib
import sys

import pytest
import yaml

from conformance.entry_calls import cli

ROOT = pathlib.Path(__file__).resolve().parent.parent
COMPOSER = {"autoload": {"psr-4": {"App\\": "src/"}}, "autoload-dev": {"psr-4": {"App\\Tests\\": "tests/"}}}


def _php(root, files, rules=None):
    root.mkdir(parents=True, exist_ok=True)
    (root / "composer.json").write_text(json.dumps(COMPOSER), encoding="utf-8")
    for rel in files:
        stem = pathlib.PurePosixPath(rel).stem
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(f"<?php\nclass {stem}\n{{\n    public function run()\n    {{\n        return 1;\n    }}\n}}\n",
                                encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")


def _untested(root):
    code, out = cli(root, "check", ".", "--format", "json")
    return sorted(v["file"] for v in json.loads(out)["violations"] if v["type"] == "test_presence")


def run_equal_stems(root):
    files = ["src/AliasPackage.php", "src/RootAliasPackage.php", "src/Auth/Response.php", "src/Http/Response.php",
             "tests/RootAliasPackageTest.php", "tests/Http/ResponseTest.php"]
    _php(root / "plain", files)
    _php(root / "listed", files, {"test_presence": {"patterns": ["*{stem}Test.php"]}})
    return _untested(root / "plain") == _untested(root / "listed") == ["src/AliasPackage.php"]


def run_appended_longer_stem(root):
    files = ["src/Cart.php", "src/Coupon.php", "tests/CartCouponTest.php"]
    shared = {"test_presence": {"patterns": ["{stem}*Test.php"]}}
    _php(root / "shared", files, shared)
    _php(root / "appended", files, {**shared, "languages": {"php": {"test_presence": {
        "patterns": {"append": ["*{stem}Test.php"]}}}}})
    return _untested(root / "shared") == ["src/Coupon.php"] and _untested(root / "appended") == ["src/Cart.php"]


def run_empty_append(root):
    found = []
    for rules, family in (({"test_presence": {"patterns": {"append": []}}}, None),
                          ({"language": "python"}, {"test_presence": {"patterns": {"append": []}}}),
                          ({"language": "python", "languages": {"python": {"naming": {"ignore": {"append": []}}}}},
                           None)):
        project = root / f"p{len(found)}"
        (project / ".headrace").mkdir(parents=True)
        (project / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
        (project / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
        if family is not None:
            (project / ".headrace" / "rules.python.yaml").write_text(yaml.safe_dump(family), encoding="utf-8")
        code, out = cli(project, "rules", "check")
        found.append(code == 0 and "append" not in out)
    plain = root / "plain"
    (plain / ".headrace").mkdir(parents=True)
    (plain / "a.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (plain / ".headrace" / "rules.yaml").write_text("test_presence: {patterns: []}\n", encoding="utf-8")
    code, out = cli(plain, "rules", "check")
    # the plain empty list is refused: a refusal of the rules file now (design K1, line A1)
    return all(found) and code == 1 and "a mistake in it would loosen the gate: .headrace/rules.yaml " \
        "(test_presence.patterns at line 1 is [], which should be a non-empty list" in out


def run_family_file_scope(root):
    """A family's file that cannot be loaded: an exempt file of the family carries the finding and does not pass, a
    file of the family outside the scope passes without it (the grid: tests/test_unusable_file_scope_grid.py)"""
    (root / ".headrace").mkdir(parents=True)
    for rel in ("src/main.go", "src/gen/b.go", "tools/gen.go"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("package main\n\nfunc main() {\n\tprintln(1)\n}\n", encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump({"language": "go", "scope": ["src/**"], "exemptions": [
        {"pattern": "src/gen/**", "reason": "generated"}]}), encoding="utf-8")
    (root / ".headrace" / "rules.go.yaml").write_text("size: [\n", encoding="utf-8")
    verdicts = {}
    for rel in ("src/gen/b.go", "tools/gen.go"):
        code, out = cli(root, "check", rel, "--format", "json")
        answer = json.loads(out)
        verdicts[rel] = (answer["go_ahead"], any(v["type"] == "rules_file" for v in answer["violations"]))
    return verdicts == {"src/gen/b.go": (False, True), "tools/gen.go": (True, False)}


CLAUSES = [
    ("CONFIG.md", "Two source files of equal stems in different directories each keep the test file named for the stem, "
                  "and the directory does not decide: `src/Auth/Response.php` and `src/Http/Response.php` are both "
                  "tested by `tests/Http/ResponseTest.php`.", run_equal_stems),
    ("CONFIG.md", "Over a shared list the names are added and the longest stem then judges the one list in effect, so a "
                  "file can lose its test to a longer stem when a pattern is appended: with the shared "
                  "`patterns: [\"{stem}*Test.php\"]`, `tests/CartCouponTest.php` is the test of `src/Cart.php`, and a "
                  "family's `{append: [\"*{stem}Test.php\"]}` gives it to `src/Coupon.php`, the longer stem that now "
                  "names it too.", run_appended_longer_stem),
    ("CONFIG.md", "an empty `{append: []}` adds nothing wherever a level takes the form, `test_presence.patterns` "
                  "included, and is read as if the line were not written (no error, no warning, no change from the "
                  "defaults), while the plain empty list of `test_presence.patterns` stays refused", run_empty_append),
    ("CONFIG.md", "or `{append: [...]}` holding such a list or none (`{append: []}` adds nothing, as if the line were not "
                  "written)", run_empty_append),
    ("docs/CHANGELOG.md", "a rules file that was refused for the line `test_presence: {patterns: {append: []}}`, in the "
                          "shared rules, a `languages` section or a family's file, is accepted, and `headrace rules "
                          "check` no longer exits 1 for it", run_empty_append),
    ("CONFIG.md", "a family file to the results of the files of its family only (an exempt file of that family carries "
                  "it too and does not pass, but a file outside `scope` stays outside the rules, since the scope is the "
                  "shared rules file's statement and the shared rules file loaded;", run_family_file_scope),
]


@pytest.mark.skipif(sys.platform == "win32", reason="the family file's case reads modes the same on every system; "
                    "the runs are POSIX paths")
@pytest.mark.parametrize("document,words,run", CLAUSES, ids=[f"{row[0]}-{row[1][:40]}" for row in CLAUSES])
def test_the_sentence_is_in_the_document_and_its_run_shows_it(tmp_path, document, words, run):
    assert words in (ROOT / document).read_text(encoding="utf-8")
    assert run(tmp_path)
