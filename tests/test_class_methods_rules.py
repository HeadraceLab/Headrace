"""What the rules say of methods per class for the seven languages beyond Python (the stream class-methods-check;
the design's R-1 to R-10, O3, and the lead's rulings NS4, NS9, NS10 and NS11 of 2026-12-07): the key has an effect
for their families (no "has no effect" any more), a written value is a deviation for them, a wrong value says what
runs, the presets' descriptions and init's header say that a limit switches the check on, the MCP instructions no
longer name the families present for which it is off (the designer's 11f), a baseline records their state, and headrace rules check without the extra
says once which checks are not made."""
import json
import sys

import pytest

from headrace import Headrace, cli, tree_sitter_parser

from class_methods_fixtures import SEVEN
from headrace.language_checks import CLASS_WALK_WORDS  # the seven's words, from the program's one table (the look's L3)
from _size_limits import CLASS, FUNCTION, limit, over, size_sentence

PY_CLASS = limit("python", CLASS)  # Python's built-in limit (design A)

LANGUAGES = "language: [typescript, swift, python, go]\n"


def _project(tmp_path, rules: str = "", files=None, family_files=None):
    (tmp_path / ".headrace").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text(LANGUAGES + rules, encoding="utf-8")
    for family, text in (family_files or {}).items():
        (tmp_path / ".headrace" / f"rules.{family}.yaml").write_text(text, encoding="utf-8")
    for rel, text in {"src/a.ts": SEVEN["typescript"][2](2), "Sources/B.swift": SEVEN["swift"][2](2),
                      "src/c.py": "x = 1\n", "src/d.go": "package d\n", **(files or {})}.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


def _rules_check(root, monkeypatch, capsys):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "rules", "check", "--format", "json"])
    cli.main()
    return json.loads(capsys.readouterr().out)


class _NoTreeSitter:
    def is_available(self):
        return False

    def get_supported_languages(self):
        return []

    def supports_file(self, file_path):
        return False


# ---------- headrace rules check (NS4, NS10, R-3) ----------

EXTRA_LINE = ("the tree-sitter extra is not installed: function length, duplicate bodies and nesting depth for "
              f"JavaScript/TypeScript, Go, Java, Kotlin, Rust, PHP, C#, Swift and C++, and methods per class for "
              f"{CLASS_WALK_WORDS}, are not made (install the tree-sitter "
              "extra: '/path/to/headrace[tree-sitter]' with pip install, pipx install --force or uv tool install)")


def test_rules_check_without_the_extra_names_once_the_checks_not_made(tmp_path, monkeypatch, capsys):
    """His answer A of 2026-12-05, entry 1: "one line, not per key: when the extra is not installed, headrace rules
    check gives one info line naming the checks that are not made without it" """
    monkeypatch.setattr(tree_sitter_parser, "_global_parser", _NoTreeSitter())
    found = _rules_check(_project(tmp_path), monkeypatch, capsys)
    lines = [item for item in found if item["message"] == EXTRA_LINE]
    assert len(lines) == 1 and lines[0]["level"] == "info" and found.index(lines[0]) == 1


@pytest.mark.skipif(not tree_sitter_parser.get_tree_sitter_parser().is_available(), reason="needs the extra")
def test_rules_check_with_the_extra_says_nothing_of_it(tmp_path, monkeypatch, capsys):
    found = _rules_check(_project(tmp_path), monkeypatch, capsys)
    assert not [item for item in found if "tree-sitter extra is not installed" in item["message"]]


def test_a_wrong_value_says_what_runs_for_python_and_the_seven(tmp_path, monkeypatch, capsys):
    """NS10 A: "A wrong value does not switch the check off: it is an error of rules check and the check runs at the
    built-in 20" (his reading 3 of 2026-12-05, written of a wrong value in a file that is read: it does not reach a
    refused file, his letter 11 (b) of 2026-12-22); the message names both, at the level wrong values have today"""
    # a wrong limit could loosen the gate: a refusal now (design K1, line A1), stronger than NS10 A's 20; the refused
    # file is in force nowhere (letter 11 (b))
    found = _rules_check(_project(tmp_path, "size:\n  max_class_methods: 0\n"), monkeypatch, capsys)
    [item] = [item for item in found if "max_class_methods" in item["message"] and "would loosen" in item["message"]]
    assert "(size.max_class_methods at line " in item["message"]


def test_a_family_file_of_the_seven_writing_the_key_is_no_key_without_effect(tmp_path, monkeypatch, capsys):
    """R-3: the key has an effect for the seven's families; Go keeps "has no effect" (F10)"""
    root = _project(tmp_path, family_files={"js": "size:\n  max_class_methods: 10\n",
                                            "go": "size:\n  max_class_methods: 10\n"})
    found = _rules_check(root, monkeypatch, capsys)
    no_effect = [item["message"] for item in found if "has no effect" in item["message"]]
    assert not [message for message in no_effect if "family js" in message]
    assert [message for message in no_effect if "max_class_methods" in message and "family go" in message]


OFF_LINE = "methods per class: off by default for {title} (set size.max_class_methods)"


def test_rules_check_says_the_check_is_off_for_each_language_of_the_seven_the_project_reads(tmp_path, monkeypatch,
                                                                                         capsys):
    """The designer's 11f of 2026-12-07: "The fact goes to the matrix cell, to rules check, and to the note in the
    result, where it already is." (the lead's ruling of 2026-12-08: plain rules check said nothing of it). One info
    line per language of the seven the project reads whose check is off, in the words of the result's note, as the
    line of the layers that are off; none for a language whose rules switch it on, none for Python or Go"""
    def off_lines(root):
        return [item for item in _rules_check(root, monkeypatch, capsys) if item["message"].startswith(
            "methods per class: off by default")]
    found = off_lines(_project(tmp_path / "off"))
    assert [item["message"] for item in found] == [OFF_LINE.format(title=title) for title in ("TypeScript", "Swift")]
    assert {item["level"] for item in found} == {"info"}
    swift_on = _project(tmp_path / "swift", family_files={"swift": "size:\n  max_class_methods: 30\n"})
    assert [item["message"] for item in off_lines(swift_on)] == [OFF_LINE.format(title="TypeScript")]
    assert off_lines(_project(tmp_path / "on", "size:\n  max_class_methods: 20\n")) == []


def test_rules_check_names_javascript_and_typescript_apart_where_both_are_declared(tmp_path, monkeypatch, capsys):
    """The lead's ruling of 2026-12-08 on the look's M1: the line's source is the languages the project declares or
    detects (Headrace.languages, as the removed clause had it); where JavaScript and TypeScript are both read, two
    lines, as the result's note counts them per language"""
    (tmp_path / ".headrace").mkdir(parents=True)
    (tmp_path / ".headrace" / "rules.yaml").write_text("language: [javascript, typescript]\n", encoding="utf-8")
    for rel in ("src/a.js", "src/b.ts"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("export const A = 1;\n", encoding="utf-8")
    found = [item["message"] for item in _rules_check(tmp_path, monkeypatch, capsys)
             if item["message"].startswith("methods per class: off by default")]
    assert found == [OFF_LINE.format(title=title) for title in ("JavaScript", "TypeScript")]


def test_the_documents_say_where_the_line_s_languages_come_from():
    """CONFIG.md and the CHANGELOG say what the program does: the languages the project declares or detects (the
    look's M1; a project whose files the detection does not take, such as src/a.ts alone, is a queue row)"""
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    for name in ("CONFIG.md", "docs/CHANGELOG.md"):
        text = " ".join((root / name).read_text(encoding="utf-8").split())
        assert "that the project reads and whose rules do not switch the check on" not in text, name
        assert "that the project declares or detects and whose rules do not switch the check on" in text, name


def test_the_line_of_rules_check_and_the_note_of_the_result_are_one_wording():
    from headrace.skip_notes import CLASS_METHODS_OFF_FILES_NOTE
    assert CLASS_METHODS_OFF_FILES_NOTE.format(title="Swift", files="2 files") == (
        OFF_LINE.format(title="Swift") + " (2 files)")


# ---------- enforcement_status's deviations (R-6, NS12) ----------

def test_a_written_limit_is_a_deviation_where_it_switches_the_seven_on(tmp_path):
    from headrace.config_deviations import key_deviations
    off = key_deviations(Headrace(str(_project(tmp_path / "off"))))
    assert not [item for item in off if item["key"] == "size.max_class_methods"]
    on = key_deviations(Headrace(str(_project(tmp_path / "on", "size:\n  max_class_methods: 20\n"))))
    assert [item["value"] for item in on if item["key"] == "size.max_class_methods"] == [20]
    family = key_deviations(Headrace(str(_project(tmp_path / "family", family_files={"swift": "size:\n  max_class_methods: 20\n"}))))
    assert [(item["family"], item["value"]) for item in family if item["key"] == "size.max_class_methods"] == [("swift", 20)]


# ---------- the presets and init (A6, R-8, R-10) ----------

def test_the_presets_say_that_their_limit_switches_the_check_on():
    """His reading 3 of 2026-12-05: "The preset's description says so" (both presets keep the shared key)"""
    from headrace.rule_ui import RuleUI
    seven = CLASS_WALK_WORDS
    descriptions = {template.name: template.description for template in RuleUI.TEMPLATES}
    assert descriptions["strict"] == ("strict mode - all checks enabled; its limit of methods per class also switches "
                                      f"that check on for {seven}")
    assert descriptions["relaxed"] == ("relaxed mode - relaxes the size limits for files, functions, and classes; its "
                                       f"limit of methods per class also switches that check on for {seven}")


def test_the_size_row_of_init_s_header_says_how_to_switch_the_check_on():
    """Design D: init writes each family's limits, and above the size of a family whose check is off the comment says
    how to switch it on (config_size_block), in place of the header's sentence for the seven"""
    from headrace.cli_init_header import rules_yaml_header
    from headrace.config_size_block import class_check_off, class_check_off_comment
    assert "max_class_methods" not in rules_yaml_header(with_r=False)
    off = [family for family in ("python", "js", "go", "jvm", "rust", "php", "csharp", "swift", "cpp", "r")
           if class_check_off(family)]
    assert off == ["js", "jvm", "php", "csharp", "swift", "cpp"]  # the seven languages of CLASS_WALK_WORDS
    assert all("max_class_methods" in class_check_off_comment(family) for family in off)


# ---------- the MCP instructions (O3, NS9 A) ----------

def _size_line(root):
    from headrace.mcp_server import server_instructions
    text = server_instructions(Headrace(str(root)))
    return next(line for line in text.splitlines() if line.startswith("Size limits"))


def test_the_size_sentence_names_no_language_for_which_the_check_is_off(tmp_path, monkeypatch):
    """The designer's 11f of 2026-12-07 ("Remove it. 'Off by default for the seven' is a default, not a deviation"):
    the size sentence is the same whether the check is off for TypeScript and Swift or off for TypeScript alone, with
    room for everything; the clause NS9 A had added is gone. The sentence gives the primary family's values (design A,
    ruling 12): TypeScript's, whose check is off, so it has no class clause, until a value written switches it on"""
    from headrace import mcp_server
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 9)
    head = f"Size limits (js): {limit('js')} lines per file, {limit('js', FUNCTION)} lines per function"
    tail = "; up to 10 % over a limit is an info finding. The limits of another language are given by enforcement_status."
    swift_on = _project(tmp_path / "swift", family_files={"swift": "size:\n  max_class_methods: 30\n"})
    for root in (_project(tmp_path / "off"), swift_on):
        assert _size_line(root) == head + tail
    assert _size_line(_project(tmp_path / "on", "size:\n  max_class_methods: 20\n")) == f"{head}, 20 methods per class{tail}"


def _python_project_without_rules(root):
    (root / ".headrace").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    return root


def test_a_python_project_keeps_its_size_sentence(tmp_path, monkeypatch):
    """With room for everything: Python's limits, its class clause, and the range above them"""
    from headrace import mcp_server
    monkeypatch.setattr(mcp_server, "INSTRUCTIONS_MAX_CHARS", 10 ** 9)
    assert _size_line(_python_project_without_rules(tmp_path / "py")) == size_sentence("python")


def test_at_the_budget_a_python_project_without_rules_is_sent_its_limits_with_the_range(tmp_path):
    """At the 1,500 characters the server holds: the whole text of a project without a rules file fits (1,485
    characters, the path counted at its width), the range clause in it, since the built-in default layers are written
    bare (the designer's answer 1 of 2026-12-17: only a value a rules file wrote is quoted). With them quoted it was
    1,509 and the range was not sent"""
    assert _size_line(_python_project_without_rules(tmp_path / "py")) == size_sentence("python")


# ---------- the baseline (NS11 A) ----------

def test_a_baseline_records_the_state_of_the_seven_it_reads(tmp_path):
    """NS11 A: by_family records max_class_methods for each family of the seven the project reads, null while off, so
    that switching the check on changes the record and rules check's warning tells the person"""
    from headrace.cli_baseline import _limits_now
    off = _limits_now(Headrace(str(_project(tmp_path / "off"))))
    assert off["by_family"]["js"] == {"max_class_methods": None}  # the primary family: its other limits the project's
    assert off["by_family"]["swift"]["max_class_methods"] is None
    # a family whose built-in limits differ from the primary's is recorded with them (design A, ruling 13)
    assert off["by_family"]["python"]["max_file_lines"] == limit("python")
    on = _limits_now(Headrace(str(_project(tmp_path / "on", "size:\n  max_class_methods: 20\n"))))
    assert on["by_family"]["js"] == {"max_class_methods": 20} and on["max_class_methods"] == 20


def test_switching_the_check_on_after_a_baseline_is_told_by_rules_check(tmp_path, monkeypatch, capsys):
    root = _project(tmp_path)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["headrace", "baseline"])
    cli.main()
    capsys.readouterr()
    (root / ".headrace" / "rules.yaml").write_text(LANGUAGES + "size:\n  max_class_methods: 20\n", encoding="utf-8")
    messages = [item["message"] for item in _rules_check(root, monkeypatch, capsys)]
    assert [message for message in messages if "baseline was taken under other size limits of the family js" in message]


# ---------- NS10 at every level where the key can be written (the independent look, MEDIUM) ----------

PAST = over("python", "max_class_methods")  # a class past the range of Python's built-in limit (design A)
# (NS10 A's words of a wrong value, "using 30, Python's built-in limit, ...", are gone: a wrong value refuses its file,
# which is in force nowhere, the designer's letter 11 (b) of 2026-12-22)


def _wrong(tmp_path, monkeypatch, capsys, rules="", family_files=None, files=None):
    root = _project(tmp_path, rules, family_files=family_files, files=files)
    return root, [item["message"] for item in _rules_check(root, monkeypatch, capsys) if "max_class_methods" in
                  item["message"] and not item["message"].startswith("methods per class: off by default")]  # 11f's line


@pytest.mark.parametrize("where", ["section", "file"])
def test_a_wrong_value_in_family_rules_says_what_runs(tmp_path, monkeypatch, capsys, where):
    """NS10 A at the family level, now a refusal of the file that holds the wrong value (design K1, line A1)"""
    rules, files = ("languages:\n  js:\n    size:\n      max_class_methods: x\n", None) if where == "section" else \
        ("", {"js": "size:\n  max_class_methods: '30'\n"})
    root, found = _wrong(tmp_path, monkeypatch, capsys, rules, files, {"src/big.ts": SEVEN["typescript"][2](PAST)})
    place = "languages.js.size.max_class_methods" if where == "section" else "size.max_class_methods"
    assert len(found) == 1 and f"({place} at line " in found[0], found  # a refusal (design K1, line A1)


def test_a_wrong_value_in_family_rules_under_a_valid_shared_one_names_the_shared_value(tmp_path, monkeypatch, capsys):
    root, found = _wrong(tmp_path, monkeypatch, capsys, "size:\n  max_class_methods: 4\n",
                         {"swift": "size:\n  max_class_methods: 0\n"}, {"src/big.swift": SEVEN["swift"][2](5)})
    assert len(found) == 1 and "rules.swift.yaml (size.max_class_methods at line " in found[0], found  # refused (A1)
    if tree_sitter_parser.get_tree_sitter_parser().is_available():  # the shared value applies to the family's files
        result = Headrace(str(root)).check_file("src/big.swift")
        assert "class 'Big' exceeds 4 methods (5 methods)" in [v.message for v in result.violations]


@pytest.mark.parametrize("group", ["overrides", "size.overrides"])
def test_a_wrong_value_in_an_entry_says_what_runs(tmp_path, monkeypatch, capsys, group):
    """NS10 A at the entry level, now a refusal of the rules file (design K1, line A1)"""
    entry = "  - pattern: 'src/**'\n    max_class_methods: 0\n"
    rules = f"overrides:\n{entry}" if group == "overrides" else "size:\n  overrides:\n" + "".join(
        "  " + line + "\n" for line in entry.splitlines())
    root, found = _wrong(tmp_path, monkeypatch, capsys, rules, None, {"src/big.ts": SEVEN["typescript"][2](PAST)})
    assert len(found) == 1 and f"({group}[1].max_class_methods at line " in found[0], found  # a refusal (A1)


def test_the_line_without_the_extra_says_how_to_install_it_in_the_notes_words():
    """The install words are the notes' own (skip_notes), read, not copied (the look's L6)"""
    from headrace import skip_notes
    from headrace.cli_rules import _install_words
    note = skip_notes.FUNCTION_LENGTH_SKIPS["Go"][tree_sitter_parser.NOT_INSTALLED]
    assert note.endswith(f"({_install_words()})") and EXTRA_LINE.endswith(f"({_install_words()})")


def test_the_announced_entries_allow_the_change_and_no_bare_structural_line_elsewhere():
    """Guard 2 (the look's L4): each entry of class-methods-check allows the lines its change makes, in the outputs it
    makes them in; a bare structural line (an opening or closing brace, an empty line, a "level"/"file" line) added to
    another output is stray or unannounced, as the size-words entry was held"""
    import fnmatch
    from conformance.announced import entry_or_skip, stray_lines
    entries = [entry_or_skip(name) for name in ("class-methods-check-off-by-default", "class-methods-check-baseline-state",
                                                "class-methods-check-rules-check-line-harness")]  # skip where consumed

    def matched(key):
        name = key.split("/", 1)[1]
        return [entry for entry in entries if any(fnmatch.fnmatchcase(key, p) or fnmatch.fnmatchcase(name, p)
                                                  for p in entry.get("harness_outputs") or ())]
    off = "methods per class: off by default for this language (set size.max_class_methods)"
    assert stray_lines("", f'      "{off}",\n', matched("ts3.12/ky/check.out")) == []
    assert stray_lines("", '  "by_family": {\n    "js": {\n      "max_class_methods": null\n    }\n  },\n',
                       matched("ts3.12/ky/baseline.json")) == []
    for key, line in (("ts3.12/ky/check.out", "  {"), ("ts3.12/ky/check.out", "  },"), ("py3.12/ky/report.out", ""),
                      ("ts3.12/ky/mcp.out", '    "level": "info",'), ("py3.12/ky/check.out", '    "file": null'),
                      ("ts3.12/ky/baseline.json", '    "level": "info",')):
        found = matched(key)
        assert not found or stray_lines("", line + "\n", found) == ["+" + line], (key, line)
    assert matched("ts3.12/ky/rules.out") == [] and matched("py3.12/ky/rules.out")  # the line exists without the extra
