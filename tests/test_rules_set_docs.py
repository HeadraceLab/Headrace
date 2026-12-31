"""Step D3 of rules per language, the documents (design 0.3.3, section 6, row "Documents"; the designer's answers C2,
C3, C9, C10, E-a to E-h, G7): GUIDE says "one set of rules"; CONFIG.md carries the model and the facts of the first
reply, each in its place; what init writes for several families, the templates and rules check --families are
described as the program does them, and every example runs as it says."""
import re
import sys
from pathlib import Path

from headrace import cli
from test_cli_init_families import CPP, GO, PYTHON, _write, controlled_path  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]


def _text(name: str) -> str:
    return " ".join((ROOT / name).read_text(encoding="utf-8").split())


def _section(name: str, heading: str) -> str:
    text = (ROOT / name).read_text(encoding="utf-8")
    start = text.index(heading)
    end = text.find("\n## ", start + len(heading))
    return " ".join(text[start:end if end > 0 else None].split())


def test_readme_speaks_of_one_set_of_rules():
    readme = _text("docs/GUIDE.md")
    assert "### 3. Architecture as code: one set of rules for every session" in (ROOT / "docs/GUIDE.md").read_text(
        encoding="utf-8")
    assert "one rules file for every session" not in readme and "One rules file holds" not in readme
    assert "One set of rules holds every agent" in readme


def test_config_md_carries_the_model_as_a_figure():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    figure = re.search(r"```\nrules of a file  = (.*?)```", text, re.S).group(0)
    for part in ("built-in defaults of its family", ".headrace/rules.yaml", ".headrace/rules.<family>.yaml",
                 "languages.<family>", "overrides, exemptions",  # the top-level list (answer 41)
                 ".headrace/enforcement.json (never overlaid)"):
        assert part in figure, part


def test_the_facts_of_the_first_reply_are_each_in_their_place():
    rules = _section("CONFIG.md", "### Rules per language (`languages`)")
    # E-a: the primary family, also set from outside
    assert ("The project language, whose family is the primary family, is the first language that `--language`, "
            "`HEADRACE_LANGUAGE`, or the `language` parameter of the Python API names, else the first that the key "
            "`language` names, else the first the scan finds.") in rules
    # E-b and E-c: the gate
    assert ("The enforcement settings come from `.headrace/enforcement.json` or, without it, from the `enforcement` "
            "section of `.headrace/rules.yaml`, never from a rules file given with `--config`, `HEADRACE_CONFIG`, or "
            "`config_path`, and are not a level of this chain") in rules
    assert ("The gate's own settings cannot be changed by family rules; a family's limits and severities do change "
            "what the gate sees for that family's files.") in rules
    # E-g: one composition, checkers per language, the key table and the normaliser
    assert ("Every check reads its rules from one composition, `Headrace.rules_for(path)`; the checkers are built once "
            "per language from the rules of its family, and a test generated from the table of keys holds that both "
            "give the same value.") in rules
    assert "the types of the values are checked when the rules are read" in rules
    # E-e: the reach table
    assert "`naming.variables` (R)" in rules
    assert "`unused_imports` (an effect for Python files) and `r` (an effect for R files) among them" in rules
    # E-h: the first matching entry
    assert "the first entry whose pattern matches a file and that sets a size key applies to it" in rules  # answer 41
    # E-d: the agent's tools and a host's own file tool
    assert ("A host's own file tool is outside Headrace and can write these files; the MCP server then notes in the "
            "answers of its tools that the rules changed after the session read them (`rules_file_note`).") in _text(
        "CONFIG.md")
    # C2: --config on check and rules check only; two rules files in one directory share its family files
    load = _section("CONFIG.md", "### Load order")
    assert "`--config` is an option of `check` and `rules check`" in load
    assert "two rules files in one directory share its family files" in load


def test_the_documents_describe_init_for_several_families_and_its_example_runs(tmp_path, monkeypatch, capsys):
    load = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    example = re.search(r"```yaml\n(# Headrace rules of the family cpp, .*?)```", load, re.S).group(1)
    root = _write(tmp_path / "p", PYTHON, GO, CPP)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement"])
    assert cli.main() == 0
    out = capsys.readouterr().out.splitlines()
    assert (root / ".headrace" / "rules.cpp.yaml").read_text(encoding="utf-8") == example
    line = "no family file for go: nothing in its rules differs from the rules already in effect"  # D4 rulings 2, 3
    assert line not in out and f"`{line}`" in _text("CONFIG.md")  # design D: go gets its family file (its size)
    for name in ("CONFIG.md", "docs/GUIDE.md"):
        assert "`headrace init --single-file`" in _text(name), name
    assert "headrace init . --single-file" in (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")


def test_the_documents_describe_the_templates_as_the_program_does_them(tmp_path, monkeypatch, capsys):
    root = _write(tmp_path / "p", PYTHON, GO)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "rust_standard"])
    assert cli.main() == 2
    error = capsys.readouterr().err.strip()
    config = _text("CONFIG.md")
    assert f"`{error}`" in config
    assert ("a language's standard template writes its own family's rules, and a framework template the shared rules"
            in config)
    assert "in a project of one family as in one of several (a change: a project of one family took any template" in config
    assert "every template writes the rules file, as before" in config  # the ruling Q35 c
    # T-08 (review of D3, finding 1): a template is no run-time level
    assert "A template is applied when a rules file is written and takes part through that file" in config


def test_the_documents_describe_rules_check_families_as_the_program_prints_it(tmp_path):
    from headrace.cli_rules import lint_rules
    root = _write(tmp_path / "p", PYTHON, GO, {".headrace/rules.yaml": "size: {max_file_lines: 400}\n",
                                               ".headrace/rules.go.yaml": "size: {max_function_lines: 80}\n"})
    messages = [f["message"] for f in lint_rules(root, families=True)]
    check = _section("CONFIG.md", "### Checking the rules file")
    quoted = re.findall(r"`((?:family go: naming|go: naming)[^`]*)`", check)  # the view's (R3-15: --families)
    assert len(quoted) == 2
    header = quoted[0].removesuffix("; ...")
    assert any(message.startswith(header) for message in messages) and quoted[1] in messages
    assert "headrace rules check . --families" in (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")


def test_the_readme_s_instructions_say_the_limits_as_today_and_the_family_sentence():
    readme = _text("docs/GUIDE.md")
    # design A: the primary family's limits, named where the families' limits differ; the range and the pointer to
    # each family's where the text fits
    assert ("the size limits with their soft thresholds (those in effect for the files of the project's primary "
            "language family, its own rules and range included, with a class clause where its methods-per-class check "
            "runs; named where "
            "the project reads another family whose limits differ, `Size limits (python): ...`; where the text still "
            "fits, the range above them and, with such a family, a pointer to `enforcement_status`, whose `size_limits` "
            "gives each family's); for a project with rules per language family, a sentence naming those families when it fits, a "
            "shorter pointer to a checked file's `thresholds.sources` when only that fits, and nothing about them "
            "otherwise") in readme


def test_the_api_reference_describes_the_named_file_and_the_languages_key():
    api = _text("docs/API.md")
    assert 'RuleUI(".", family="go")' in api
    assert "In a project of several language families (the families of the project languages" in api
    assert "the key `languages`, before `notes`," in api


# the template of another family than the project language's (R3-20; review of D4, finding 3)
EXCEPTION = ("for the standard template of another family in a project of several language families")


def test_the_older_paragraphs_on_the_template_header_name_the_exception(tmp_path, monkeypatch, capsys):
    """Review of D3, finding 4: docs/API.md (init_project) and CONFIG.md section 14 said the rules file's header always
    names the template; the exception holds as init does it"""
    api = _text("docs/API.md")
    assert EXCEPTION in api[api.index("`init_project(root"):]
    assert EXCEPTION in _section("CONFIG.md", "### Templates (`headrace init --template`)")
    root = _write(tmp_path / "p", PYTHON, GO)
    monkeypatch.setattr(sys, "argv", ["headrace", "init", str(root), "--no-enforcement", "--template", "go_standard"])
    assert cli.main() == 0
    assert "template" not in (root / ".headrace" / "rules.yaml").read_text(encoding="utf-8").splitlines()[0]
    assert "template go_standard" in (root / ".headrace" / "rules.go.yaml").read_text(encoding="utf-8").splitlines()[0]
