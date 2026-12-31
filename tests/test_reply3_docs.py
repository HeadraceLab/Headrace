"""Step D4 of rules per language (the designer's third reply, section 6; rows R3-08 and R3-26): the documents say
what the program now does for every row of the reply, and every example they give is run here."""
import re
import sys
from pathlib import Path

from headrace import Headrace, cli
from headrace.cli_rules import lint_rules
from test_cli_init_families import GO, PYTHON, _write
from test_cli_init_families import controlled_path  # noqa: F401  (autouse: init's last lines do not depend on the host)

ROOT = Path(__file__).resolve().parents[1]


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def _quoted(text: str, start: str) -> str:
    """The code span of text that starts with start"""
    found = re.search(r"`(" + re.escape(start) + r"[^`]*)`", text)
    assert found, start
    return found.group(1)


def test_config_md_says_that_a_file_beside_the_shared_file_is_now_read():
    """R3-08: the CHANGELOG entry and one sentence in CONFIG.md's section on family files"""
    assert ("A project that already keeps a file `rules.<name>.yaml` beside its rules file has it read from this "
            "version on: rename it when it holds no family's rules.") in _text("CONFIG.md")
    assert "A project that already keeps a file named `rules.<name>.yaml` beside its rules file" in _text(
        "docs/CHANGELOG.md")


def test_config_md_says_what_counts_as_family_rules_and_its_example_runs(tmp_path):
    """R3-00, R3-02, R3-22"""
    config = _text("CONFIG.md")
    assert ("A `languages` entry or a family file counts as family rules when it can be read and sets at least one "
            "key that family rules may hold and that has an effect for the family's files, valid or not.") in config
    assert ("a Go file whose rules write `max_class_methods: 30` keeps the shared limit of 20 methods, and `headrace "
            "rules check` warns about the key") in config
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.go.yaml": "size: {max_class_methods: 30}\n"})
    assert Headrace(str(root)).check_file("svc/main.go").thresholds["max_class_methods"] == 20
    assert ".headrace/rules.go.yaml: size.max_class_methods has no effect for the files of the family go" in [
        f["message"] for f in lint_rules(root) if f["level"] == "warning"]


def test_config_md_s_rules_check_examples_are_what_rules_check_prints(tmp_path):
    """R3-11, R3-15, R3-24"""
    config = _text("CONFIG.md")
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": "size: {max_file_lines: 400}\n",
                                               ".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})
    assert _quoted(config, "family go: rules from ") in [f["message"] for f in lint_rules(root)]
    assert _quoted(config, "primary family python: ") in [f["message"] for f in lint_rules(root, families=True)]
    (root / ".headrace" / "rules.yaml").unlink()
    assert _quoted(config, "no shared rules file; family files: go;") in [f["message"] for f in lint_rules(root)]


def test_config_md_says_when_a_file_and_an_entry_conflict(tmp_path):
    """R3-10, R3-13"""
    config = _text("CONFIG.md")
    assert ("When the family file and the family's `languages` entry are both family rules, the file is used, the "
            "entry is neither read nor linted, and `headrace rules check` reports it as an error, `languages.<family> is "
            "not read: rules.<family>.yaml is used`; a family file that cannot be read, or sets no such key, lets the "
            "entry stand in (a file that cannot be read is reported once), and an entry that sets no such key gives no "
            "conflict.") in config
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": "languages:\n  go: {size: {max_file_lines: 4}}\n",
                                               ".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})
    assert "rules file .headrace/rules.yaml: languages.go is not read: rules.go.yaml is used" in [
        f["message"] for f in lint_rules(root) if f["level"] == "error"]


def test_config_md_says_how_a_family_is_named_and_which_level_a_message_names():
    """R3-17, R3-12"""
    config = _text("CONFIG.md")
    assert ("An output meant for a person writes a family of one language by its name alone (`python`, `go`, `rust`, "
            "`php`, `csharp`, `swift`, `cpp`, `r`) and a family of several as `<family> = <languages>`, the languages "
            "joined by ` + ` (`js = JavaScript + TypeScript`, `jvm = Java + Kotlin`)") in config
    assert ("\"using the value of the shared rules\" where the rules file sets the key and its value reaches the "
            "family, and \"using the built-in defaults\" where it does not") in config


def _init(monkeypatch, capsys, root, *flags):
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", *flags])
    capsys.readouterr()
    code = cli.main()
    captured = capsys.readouterr()
    return code, captured.out.splitlines(), captured.err.splitlines()


def test_config_md_s_init_paragraph_and_its_examples(tmp_path, monkeypatch, capsys):
    """R3-18 as the designer's answers Q11 and Q12 of 2026-11-24 correct it, R3-20, R3-21"""
    config = _text("CONFIG.md")
    assert ("the families of the project languages: the project language's family, unless the scan finds no file of "
            "it, and those of the other project languages; Python and JavaScript/TypeScript, whose files every "
            "project checks, count as a family of their own only for a template of theirs (a JavaScript-only project "
            "without `package.json`, read as a Python project, is a project of one family)") in config
    assert ("writes the rules of the project language's family into the rules file, as for a project of one family, "
            "and a family file for each other family, which holds the family's size limits") in config
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.r.yaml": "{}\n"})
    _init(monkeypatch, capsys, root)
    code, out, _ = _init(monkeypatch, capsys, root, "--force")
    kept = _quoted(config, "kept ")
    assert kept.replace("rules.go.yaml", "rules.r.yaml") in out
    code, _, err = _init(monkeypatch, capsys, root, "--force", "--single-file")  # go's family file: its size limits
    refusal = _quoted(config, "error: init --force --single-file")
    assert code == 2 and err == [refusal]  # design D: the refusal names the keys that would have to move
    (root / ".headrace" / "rules.go.yaml").unlink()
    code, out, err = _init(monkeypatch, capsys, root, "--force", "--single-file")  # beside a file that is no source
    left = _quoted(config, "left .headrace/rules.go.yaml beside")
    assert code == 0 and not err and left.replace("rules.go.yaml", "rules.r.yaml") in out


def test_readme_api_agents_and_the_changelog_say_what_the_program_now_does():
    """R3-26 (with R3-03, R3-04, R3-15, R3-18, R3-20, R3-16)"""
    readme, api, agents, log = (_text(name) for name in ("docs/GUIDE.md", "docs/API.md", "docs/AGENTS.md",
                                                         "docs/CHANGELOG.md"))
    assert ("and `families`, each language family with rules of its own and their source, when some family has "
            "them") in readme
    assert ("and `by_family`, the limits of each language family whose rules set some, when there are such "
            "families, as a baseline records them (`headrace trend` then adds one line saying so)") in readme
    assert ("`headrace rules check` names each family with rules of its own and their source, and `headrace rules check "
            "--families` shows the rules in effect for each family, key by key") in readme
    assert ("holds the rules of each family other than the project language's whose rules differ from what is in "
            "effect for it") in api
    assert "and which language families have rules of their own" in agents
    for words in ("for each such family other than the project language's",
                  "by default one info per family with rules of its own",
                  "`enforcement_status` names the families with rules of their own",
                  "a size trend snapshot records `by_family`",
                  "the template of the project language's family writes the rules file as before"):
        assert words in log, words
    assert "points to `headrace rules check`;" not in log  # D3's entry, brought to what the program does


def test_config_md_says_which_line_a_non_source_family_file_does_not_get_and_it_runs(tmp_path):
    """Review of D4, finding 1: no default line, but D2's info naming the file read"""
    config = _text("CONFIG.md")
    assert ("no line `family <family>: rules from ...` of `headrace rules check` (the info `rules file of the family "
            "<family>: <family file>` still names a family file that is read)") in config
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.go.yaml": "size: {max_class_methods: 9}\n"})
    messages = [f["message"] for f in lint_rules(root)]
    assert "rules file of the family go: .headrace/rules.go.yaml" in messages
    assert not [m for m in messages if m.startswith("family go: rules from ")]


def test_the_readme_and_the_api_reference_describe_init_as_it_now_is(tmp_path, monkeypatch, capsys):
    """Review of D4, finding 3"""
    readme, api = _text("docs/GUIDE.md"), _text("docs/API.md")
    assert ("it writes the rules of the project language's family into `.headrace/rules.yaml` and a family file "
            "`.headrace/rules.<family>.yaml` for each other family, holding its size limits and the keys whose values "
            "differ from the rules already in effect for it") in readme
    assert ("for the standard template of another family in a project of several language families, the rules file is "
            "written as without a template and the first line of the family file's header names the template; the "
            "template of the project language's family writes the rules file as above") in api
    assert ("2 for an unknown template, which prints `error: unknown template 'x' (one of: ...)`, for a language's "
            "standard template whose family is none of the families `init` writes for (the paragraph on what `headrace init` "
            "writes in section 1 of CONFIG.md), and for `force` with "
            "`single_file` beside a family file that holds family rules (`error: init --force --single-file writes "
            "the family rules into .headrace/rules.yaml, but ...`), each writing nothing; with `force` and `single_file` "
            "beside family files that hold none") in api
    assert ("With `force` it removes no family file, and names those of an earlier run that it did not write and that "
            "are still read: `kept <files>: init --force removes no family file, and <it is or they are> still read`") in api
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.r.yaml": "size: {max_file_lines: 9}\n"})
    _init(monkeypatch, capsys, root)  # design D: go's family file is init's own; the r file one it does not write
    code, out, _ = _init(monkeypatch, capsys, root, "--force")
    assert "kept .headrace/rules.r.yaml: init --force removes no family file, and it is still read" in out


def test_the_other_paragraphs_on_templates_name_the_family_that_is_not_the_project_language_s():
    """Review of D4, finding 3, the pass over the documents: CONFIG.md section 14 and the MCP tool's refusal"""
    assert ("Only for the standard template of another family in a project of several language families (not the "
            "project language's), the rules file is written as without a template") in _text("CONFIG.md")
    assert ("a language's standard template whose family is none of the project's (the paragraph on what `headrace init` "
            "writes in section 1 of CONFIG.md), in a project of one family as in one of several, as `{\"error\": ...}`"
            in _text("docs/API.md"))  # the ruling Q35
