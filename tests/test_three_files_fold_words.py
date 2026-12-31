"""M1 of the second look (class A): the fold of a directory's outputs for a person names each kind of file that cannot
be loaded from the finding's own structure (core_rules_file's Unloaded), never from a second reading of its words. A
table: every kind (the shared rules file, a family file, the enforcement file, the family files of a directory that
cannot be listed, the files of a directory that cannot be searched) x every text output that folds (check's text and
Markdown, pre-commit, report's Markdown and HTML) names it with its own words."""
import contextlib
import os
import stat
import sys

import pytest

from conformance.entry_calls import cli, git_staged

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX modes")

RULES = "language: [python, go]\n"
GO = "package main\n\nfunc main() {\n\tprintln(1)\n}\n"


def _project(root, kind):
    (root / ".headrace").mkdir(parents=True)
    (root / "app.py").write_text("def main():\n    return 1\n", encoding="utf-8")
    (root / "lib.py").write_text("def other():\n    return 2\n", encoding="utf-8")
    (root / "go.mod").write_text("module example.com/demo\n\ngo 1.21\n", encoding="utf-8")
    (root / "main.go").write_text(GO, encoding="utf-8")
    (root / ".headrace" / "rules.yaml").write_text("size: [\n" if kind == "rules" else RULES, encoding="utf-8")
    if kind == "family":
        (root / ".headrace" / "rules.go.yaml").write_text("- a\n", encoding="utf-8")
    if kind == "enforcement":
        (root / ".headrace" / "enforcement.json").write_text("[1]", encoding="utf-8")
    git_staged(root)
    return root


# kind -> (the mode of .headrace, the words every folded output must hold, words none may hold): at mode 0 the rules
# file, the enforcement file (whether it is there cannot be told) and the family files (the directory cannot be
# listed either) are three groups, each named by its own words
KINDS = {
    "rules": (None, ("the rules file",), "the family files"),
    "enforcement": (None, ("the enforcement file",), "the rules file"),
    "family": (None, ("every file of the family go",), "every file (the rules file"),
    "unlisted": (0o111, ("the family files",), "the rules file"),
    "unsearchable": (0, ("the rules file", "the enforcement file", "the family files"), "every file of the family"),
}
OUTPUTS = {"check text": ("check", "."), "check markdown": ("check", ".", "--format", "markdown"),
           "pre-commit": ("pre-commit", "--staged"), "report markdown": ("report", "--format", "markdown"),
           "report html": ("report", "--format", "html")}


@contextlib.contextmanager
def _mode(directory, mode):
    if mode is None:
        yield
        return
    os.chmod(directory, mode)
    try:
        yield
    finally:
        os.chmod(directory, stat.S_IRWXU)


@pytest.mark.parametrize("output", list(OUTPUTS))
@pytest.mark.parametrize("kind", list(KINDS))
def test_every_kind_is_named_by_its_own_words_in_every_folded_output(tmp_path, kind, output):
    mode, words, never = KINDS[kind]
    root = _project(tmp_path / "p", kind)
    if mode is not None and os.geteuid() == 0:
        pytest.skip("a root user searches and lists every directory")
    with _mode(root / ".headrace", mode):
        code, out = cli(root, *OUTPUTS[output])
    text = out.replace("&#x27;", "'")
    assert all(each.lower() in text.lower() for each in words), text
    assert never.lower() not in text.lower(), text


def test_the_fold_reads_the_structure_of_the_finding_not_its_words():
    from headrace.cli_rules_fold import fold_of
    from headrace.core_rules_file import FAMILY_FILES, Unloaded, finding
    made = finding(Unloaded(".headrace/rules.<family>.yaml", "the directory .headrace cannot be listed (x)",
                            kind=FAMILY_FILES))
    made.file = "a.py"
    made.message = "the rules file .headrace/rules.yaml cannot be loaded (y): no file passes until a person repairs it"
    [group] = fold_of([{"file": "a.py", "violations": [made]}])
    assert group.kind == FAMILY_FILES, group
