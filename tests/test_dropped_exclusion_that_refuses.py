"""A dropped exclusion item whose loss does more than widen what its list covers refuses the rules file (the looks
k1a3g-1 and k1a3g-x1 of 2026-12-24). The designer's Ruled 4 lets a non-string exclusion be said and
dropped because the drop "widens coverage", and keeps "refusal for every other wrong item", among them "any wrong item
whose loss would leave files out"; and "a mistake in a gate setting never loosens the gate" (his words too). Two lists
where the loss is no mere widening: second_opinion.protect, whose exclusion was all that closed the project, and scope
while scan.detect_by_files reads the languages from its files. Each with twins, where the loss only widens: a warning
that names the item, exit 0. The second half holds the
rest of his sentence: every other wrong item refuses, whatever stands beside it ("one wrong item refuses
the rules file"; the lead's ruling of 2026-12-24, 07:50)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from conformance.entry_calls import cli, tool
from headrace import Headrace, safe_write_file

ROOT = Path(__file__).resolve().parents[1]
# The refusal of an exclusion of protect: the list was compared with it and without it, and its loss opens the project
REFUSAL = "error: rules file cannot be loaded, a mistake in it would loosen the gate: .headrace/rules.yaml ("
# A refusal by a rule about the file, which claims no effect: a wrong item (k1a3k-2), and an exclusion of the scope
# while detection reads it, where nothing of the project is asked (k1a3l-1)
BY_THE_RULE = "error: rules file cannot be loaded: .headrace/rules.yaml ("
GOOD = "def good_value():\n    return 2\n"
RIGHT = "; a right value is an exclusion alone, without a note after it, such as '!docs/**')"

OPINION = "second_opinion:\n  command: [tools/review]\n  protect:\n"
# k1a3g-1: the glob leads out of the project, so the exclusion is all that closes a file of it
PROTECT = OPINION + "    - '../shared/**'\n    - '!docs/**': notes\n"
# k1a3g-x1: six Go functions in camel case, two Java files in the directory the scope leaves out, no marker
GO = "package a\n\n" + "".join(f"func load{name}() int {{\n\treturn {index}\n}}\n\n" for index, name in
                               enumerate(("All", "One", "Two", "Few", "Many", "Rest")))
JAVA = "public class {name} {{\n}}\n"
DETECTED = "scan:\n  detect_by_files: true\n"
SCOPE = "scope:\n  - src/**\n  - '!src/old/**': legacy\nnaming:\n  functions: snake_case\n"


def _project(root, rules, files):
    for name, text in {".headrace/rules.yaml": rules, **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root)], check=True)  # a real one: safe_write refuses over one git cannot use
    return root


def _python(root, rules):
    return _project(root, rules, {"src/a.py": GOOD, "docs/b.py": GOOD})


def _go(root, rules, more=None):
    return _project(root, rules, {"src/a.go": GO, "src/old/A.java": JAVA.format(name="A"),
                                  "src/old/B.java": JAVA.format(name="B"), **(more or {})})


def _refusals(out):
    return [line for line in out.splitlines() if line.startswith("error: rules file cannot be loaded")]


def _check(root, rel):
    code, out = cli(root, "check", rel, "--format", "json")
    answer = json.loads(out)
    return code, answer["go_ahead"], [found["type"] for found in answer["violations"]]


def _refused_on_every_road(root, rel):
    """rel does not pass by the command (one file, the project), the MCP tool and the API: the rules_file finding"""
    code, go_ahead, types = _check(root, rel)
    assert (code, go_ahead, types.count("rules_file")) == (1, False, 1), types
    code, out = cli(root, "check", ".", "--format", "json")
    assert code == 1 and "rules_file" in [found["type"] for found in json.loads(out)["violations"]], out
    code, out = cli(root, "check", rel, "--config", ".headrace/rules.yaml", "--format", "json")
    assert code == 1 and "rules_file" in [found["type"] for found in json.loads(out)["violations"]], out
    answer = tool(root, "check_file", {"file_path": rel})
    assert "rules_file" in json.dumps(answer), answer
    result = Headrace(str(root)).check_file(rel)
    assert "rules_file" in [found.type for found in result.violations] and not result.go_ahead


def _one_warning(root, place, line):
    """rules check exits 0 and names the dropped item once, as a warning"""
    code, out = cli(root, "rules", "check")
    assert code == 0 and not _refusals(out), out
    [said] = [row for row in out.splitlines() if f"{place} at line {line} is " in row]
    assert said.startswith("warning: ") and "an exclusion that is no glob, dropped" in said, said


# ---------- second_opinion.protect: the exclusion was all that closed the project (k1a3g-1) ----------

def test_an_exclusion_that_alone_closes_the_project_refuses_and_says_why(tmp_path):
    code, out = cli(_python(tmp_path, PROTECT), "rules", "check")
    assert code == 1, out
    [line] = _refusals(out)
    assert line.startswith(REFUSAL + "second_opinion.protect[2] at line 5 is {'!docs/**': notes}, "), line
    assert "it would close no file instead of every file but those its exclusions name" in line, line
    assert line.endswith(RIGHT), line
    assert "cover more than written" not in out, out


def test_no_road_passes_a_file_beside_it_and_safe_write_stays_closed(tmp_path):
    root = _python(tmp_path, PROTECT)
    _refused_on_every_road(root, "src/a.py")
    assert safe_write_file("src/a.py", GOOD, str(root))["action"] == "rejected"


def test_written_right_the_same_protect_closes_every_file_but_docs(tmp_path):
    root = _python(tmp_path, PROTECT.replace("'!docs/**': notes", "'!docs/**'"))
    code, out = cli(root, "rules", "check")
    assert code == 0 and "closes every file of the project but those they name" in out, out
    assert safe_write_file("src/a.py", GOOD, str(root))["action"] == "rejected"
    assert safe_write_file("docs/b.py", GOOD, str(root))["action"] == "written"


@pytest.mark.parametrize("items, place, line", [
    ("    - 'src/**'\n    - '!docs/**': notes\n", "second_opinion.protect[2]", 5),
    # an exclusion that stays closes every file but its own: the loss closes docs too, it only widens
    ("    - '../shared/**'\n    - '!gen/**'\n    - '!docs/**': notes\n", "second_opinion.protect[3]", 6),
    ("    - '!gen/**'\n    - '!docs/**': notes\n", "second_opinion.protect[2]", 5),
    # an exclusion that leads out of the project closes nothing, written right too
    ("    - '../shared/**'\n    - '!../docs/**': notes\n", "second_opinion.protect[2]", 5),
], ids=["a-glob-inside", "an-exclusion-stays-beside-a-glob-outside", "an-exclusion-stays", "it-leads-out"])
def test_where_the_loss_only_widens_protect_it_stays_a_warning(tmp_path, items, place, line):
    root = _python(tmp_path, OPINION + items)
    _one_warning(root, place, line)
    assert "rules_file" not in _check(root, "src/a.py")[2]


def test_a_protect_without_an_opinion_closes_nothing_either_way_and_warns(tmp_path):
    root = _python(tmp_path, PROTECT.replace("  command: [tools/review]\n", ""))
    _one_warning(root, "second_opinion.protect[2]", 4)


# ---------- scope while scan.detect_by_files reads the languages from its files (k1a3g-x1) ----------

def test_an_exclusion_of_the_scope_that_bounds_detection_refuses_and_says_why(tmp_path):
    code, out = cli(_go(tmp_path, DETECTED + SCOPE), "rules", "check")
    assert code == 1, out
    [line] = _refusals(out)
    assert line.startswith(BY_THE_RULE + "scope[2] at line 5 is {'!src/old/**': legacy}, "), line
    assert "scan.detect_by_files" in line and "which rules reach which files" in line, line
    assert line.endswith(RIGHT), line
    assert "cover more than written" not in out, out


def test_no_road_passes_the_file_whose_findings_the_loss_took_away(tmp_path):
    _refused_on_every_road(_go(tmp_path, DETECTED + SCOPE), "src/a.go")


def test_written_right_the_shared_naming_reaches_the_go_file(tmp_path):
    root = _go(tmp_path, DETECTED + SCOPE.replace("'!src/old/**': legacy", "'!src/old/**'"))
    code, go_ahead, types = _check(root, "src/a.go")
    assert (code, go_ahead, types.count("naming"), types.count("rules_file")) == (1, False, 6, 0), types


def test_a_scope_of_that_one_exclusion_refuses_too(tmp_path):
    """Nothing is left of the list, and the evidence of detection widens to every file all the same"""
    root = _go(tmp_path, DETECTED + SCOPE.replace("  - src/**\n", ""))
    code, out = cli(root, "rules", "check")
    [line] = _refusals(out)
    assert code == 1 and line.startswith(BY_THE_RULE + "scope[1] at line 4 is {'!src/old/**': legacy}, "), out


@pytest.mark.parametrize("head, line", [("", 3), ("scan:\n  detect_by_files: false\n", 5),
                                        ("language: go\n" + DETECTED, 6)],
                         ids=["not-set", "false", "the-language-is-named"])
def test_where_detection_does_not_read_the_scope_it_stays_a_warning(tmp_path, head, line):
    root = _go(tmp_path, head + SCOPE)
    _one_warning(root, "scope[2]", line)
    assert "rules_file" not in _check(root, "src/a.go")[2]


@pytest.mark.parametrize("key", ["files", "protect"])
def test_the_exclusion_of_another_list_is_not_judged_by_detection(tmp_path, key):
    """second_opinion.files bounds what the opinion is asked of, and no language is detected from it"""
    rules = DETECTED + "second_opinion:\n  command: [tools/review]\n  files:\n    - src/**\n    - '!src/old/**': legacy\n"
    root = _go(tmp_path, rules.replace("  files:", f"  {key}:"))
    _one_warning(root, f"second_opinion.{key}[2]", 7)


# ---------- what is said of a dropped item is true where it stands (k1a3g-2, k1a3g-3, k1a3g-x2) ----------

@pytest.mark.parametrize("key, head, line", [("scope", "", 2), ("second_opinion.files", "second_opinion:\n  required: "
                                                                "true\n", 4),
                                             ("second_opinion.protect", "second_opinion:\n  required: true\n", 4)])
def test_a_list_of_dropped_exclusions_only_is_an_error_that_names_each(tmp_path, key, head, line):
    """k1a3g-2: nothing of the list is left, so the value is wrong as a whole (the safe side: it covers every file, and
    exit 1); the items are named beside that line"""
    name, blank = key.split(".")[-1], "  " if head else ""
    rules = f"{head}{blank}{name}:\n{blank}  - '!gen/**': note\n{blank}  - '!vendored/**': third party\n"
    code, out = cli(_python(tmp_path, rules), "rules", "check")
    assert code == 1 and not _refusals(out), out
    assert [row for row in out.splitlines() if row.startswith("error: ")
            and f"{key} should be a non-empty list of glob patterns, ignored" in row], out
    for index, item in enumerate(("{'!gen/**': note}", "{'!vendored/**': third party}")):
        words = f"{key}[{index + 1}] at line {line + index} is {item}, an exclusion that is no glob, dropped"
        assert [row for row in out.splitlines() if row.startswith("warning: ") and words in row
                and row.endswith(f"; no item of {key} is left")], out
    assert "cover more than written" not in out and "is in force with the rest" not in out, out


@pytest.mark.parametrize("other", ["size:\n  severity: loud\n", "layers: 5\n"])
def test_no_line_says_in_force_of_a_file_refused_for_another_mistake(tmp_path, other):
    """k1a3g-3: the mistake that refuses may be read after the item or before it"""
    root = _python(tmp_path, f"scope:\n  - src/**\n  - '!src/tmp/**': scratch\n{other}")
    code, out = cli(root, "rules", "check")
    assert code == 1 and len(_refusals(out)) == 1, out
    [said] = [row for row in out.splitlines() if "scope[2] at line 3 is " in row]
    assert said.startswith("warning: ") and said.endswith("the rules file is refused, so no value of it is in force"), said
    skipped = json.loads(cli(root, "check", "src/a.py", "--format", "json")[1])["skipped_checks"]
    assert [note for note in skipped if "scope[2] at line 3 is " in note], skipped
    assert not [note for note in skipped if "is in force with the rest" in note], skipped


def test_the_twin_a_file_in_force_says_so_in_the_result(tmp_path):
    root = _python(tmp_path, "scope:\n  - src/**\n  - '!src/tmp/**': scratch\n")
    skipped = json.loads(cli(root, "check", "src/a.py", "--format", "json")[1])["skipped_checks"]
    assert [note for note in skipped if note.startswith("scope[2] at line 3 is ")
            and note.endswith("the rules file is in force with the rest of scope")], skipped


@pytest.mark.parametrize("key", ["files", "protect"])
def test_where_no_opinion_is_named_the_line_claims_no_cover(tmp_path, key):
    """k1a3g-x2: a list that is asked of nothing and closes nothing does not cover more"""
    root = _python(tmp_path, f"second_opinion:\n  {key}:\n    - 'tools/**'\n    - '!tools/gen/**': generated\n")
    code, out = cli(root, "rules", "check")
    [said] = [row for row in out.splitlines() if f"second_opinion.{key}[2] at line 4 is " in row]
    assert code == 0 and said.endswith(f"no second opinion is named, so second_opinion.{key} has no effect"), out


# ---------- every other wrong item refuses, whatever it is and whatever stands beside it -----

# The narrow case is one key, an exclusion that names something, with a plain note; none of these is it
WRONG_ITEMS = {
    "a-number": "5", "null": "null", "a-blank": "' '", "a-comma": "','", "a-list": "['lib/**']", "an-empty-list": "[]",
    "an-empty-mapping": "{}", "an-inclusion": "{'lib/**': ours}", "a-bare-sign": "'!'",
    "a-bare-sign-with-a-note": "{'!': a note}", "a-bare-sign-with-nothing": "{'!': }", "a-sign-and-a-comma": "{'!,': n}",
    "a-bare-sign-among-blanks-with-a-note": "{' ! ': a note}",
    "a-bare-sign-above-a-list": "{'!': ['lib/**']}", "a-list-below": "{'!docs/**': ['lib/**']}",
    "a-mapping-below": "{'!docs/**': {'lib/**': ours}}", "an-empty-list-below": "{'!docs/**': []}",
    "an-empty-mapping-below": "{'!docs/**': {}}",
    "two-exclusions": "{'!docs/**': notes, '!gen/**': made}", "an-exclusion-and-an-inclusion": "{'!docs/**': n, 'lib/**': m}",
    "a-list-of-exclusions": "['!docs/**', '!gen/**']", "a-list-of-an-exclusion-with-a-note": "['!docs/**': notes]",
    "two-lists-deep": "[['!docs/**']]",
}
BESIDE = {"a-glob": "'tools/**'", "an-exclusion": "'!gen/**'", "a-glob-that-leads-out": "'../shared/**'",
          "an-exclusion-that-leads-out": "'!../shared/**'", "alone": None}
NAMED = "second_opinion:\n  command: [tools/review]\n"
# list -> (what stands before its items, the indentation of an item, the place of an item, the line of the first)
LISTS = {"scope": ("scope:\n", "  ", "scope", 2), "scope-under-detection": (DETECTED + "scope:\n", "  ", "scope", 4),
         "files": (NAMED + "  files:\n", "    ", "second_opinion.files", 4),
         "protect": (NAMED + "  protect:\n", "    ", "second_opinion.protect", 4),
         "files-no-opinion": ("second_opinion:\n  files:\n", "    ", "second_opinion.files", 3),
         "protect-no-opinion": ("second_opinion:\n  protect:\n", "    ", "second_opinion.protect", 3)}
THE_RULE = (", an item that is no glob, so the files it was to name cannot be known, and one wrong item refuses the rules file; "
            "a right value is a glob, ")


def _lib(root, rules):
    return _project(root, rules, {"src/a.py": GOOD, "lib/x.py": GOOD, "docs/b.py": GOOD, "tools/r.py": GOOD})


def _said(out, place, level="warning"):
    """The one line of rules check, at level, that names the item at place"""
    [line] = [row for row in out.splitlines() if f"{place} at line " in row and row.startswith(f"{level}: ")]
    return line


def _rules(listed, kept, item):
    """(the rules file of the list with the item, after the kept one; the place of the item; its line)"""
    head, pad, key, line = LISTS[listed]
    before = f"{pad}- {kept}\n" if kept else ""
    return f"{head}{before}{pad}- {item}\n", f"{key}[{2 if kept else 1}]", line + (1 if kept else 0)


@pytest.mark.parametrize("beside", BESIDE)
@pytest.mark.parametrize("listed", LISTS)
def test_every_other_wrong_item_refuses(tmp_path, listed, beside):
    not_refused = {}
    for name, item in WRONG_ITEMS.items():
        rules, place, line = _rules(listed, BESIDE[beside], item)
        code, out = cli(_lib(tmp_path / name, rules), "rules", "check")
        found = _refusals(out)
        if code != 1 or len(found) != 1 or not found[0].startswith(f"{BY_THE_RULE}{place} at line {line} is ") \
                or THE_RULE not in found[0] or "without a note" in found[0]:
            not_refused[name] = (code, found, out)
    assert not not_refused, not_refused


@pytest.mark.parametrize("item", ["null", "{'!': a note}", "{'!docs/**': notes, '!gen/**': made}", "{'src/**': ours}"])
@pytest.mark.parametrize("listed", LISTS)
def test_no_road_passes_a_file_beside_one_and_every_write_is_closed(tmp_path, listed, item):
    root = _lib(tmp_path, _rules(listed, "'!gen/**'", item)[0])
    _refused_on_every_road(root, "lib/x.py")
    assert [safe_write_file(rel, GOOD, str(root))["action"] for rel in ("lib/x.py", "src/a.py")] == ["rejected"] * 2


@pytest.mark.parametrize("rules, place", [
    ("scope: ['src/**', null]\n", "scope[2] at line 1"), ("scope: ['!gen/**', 5]\n", "scope[2] at line 1"),
    ("second_opinion:\n  protect: ['tools/**', 5]\n", "second_opinion.protect[2] at line 2"),
    (NAMED + "  protect: [5]\n", "second_opinion.protect[1] at line 3"),
], ids=["a-null", "beside-an-exclusion", "no-opinion-named", "protect-alone"])
def test_a_refusal_by_the_rule_does_not_say_that_the_gate_would_loosen(tmp_path, rules, place):
    """The loss of none of these loosens anything: "write the effect, not a label" (k1a3k-2)"""
    root = _lib(tmp_path, rules)
    out = cli(root, "rules", "check")[1]
    [line] = _refusals(out)
    assert line.startswith(f"{BY_THE_RULE}{place} is ") and "loosen" not in out, out
    assert "loosen" not in cli(root, "check", "lib/x.py")[1]


def test_the_twin_an_exclusion_whose_loss_loosens_says_so(tmp_path):
    [line] = _refusals(cli(_python(tmp_path, PROTECT), "rules", "check")[1])
    assert line.startswith("error: rules file cannot be loaded, a mistake in it would loosen the gate: "), line


def test_the_two_older_faults_are_that_one_sentence(tmp_path):
    """k1a3h-1: src/** was to close a file and nothing kept closes one; k1a3h-2: the primary language turned"""
    root = _python(tmp_path / "p", OPINION + "    - '!../shared/**'\n    - 'src/**': our sources\n")
    assert "second_opinion.protect[2] at line 5 is {src/**: our sources}, " in _refusals(cli(root, "rules", "check")[1])[0]
    assert safe_write_file("src/a.py", GOOD, str(root))["action"] == "rejected"
    for name, scope in (("a", "['!gen/**', {'src/a.go': the service}]"), ("b", "['!gen/**', {'!src/old/**': ['lib/**']}]")):
        _refused_on_every_road(_go(tmp_path / name, f"{DETECTED}scope: {scope}{NAMING}"), "src/a.go")


@pytest.mark.parametrize("scope, value", [("src/**, !", "'!'"), ("src/**, ! , !src/gen/**", "'!'"), ("!", "'!'")])
def test_so_does_a_bare_sign_among_the_items_of_one_text(tmp_path, scope, value):
    code, out = cli(_lib(tmp_path, f'scope: "{scope}"\n'), "rules", "check")
    [line] = _refusals(out)
    assert code == 1 and line.startswith(f"{BY_THE_RULE}scope at line 1 is {value}, "), out


def test_the_twin_a_comma_too_many_in_one_text_makes_no_item(tmp_path):
    code, out = cli(_lib(tmp_path, 'scope: "src/**, , lib/**,"\n'), "rules", "check")
    assert code == 0 and "scope at line" not in out, out


def test_beside_the_item_that_refuses_the_other_dropped_items_are_named(tmp_path):
    rules = "scope:\n  - src/**\n  - '!docs/**': notes\n  - 5\n  - lib/**: ours\n  - ' '\n"
    out = cli(_python(tmp_path, rules), "rules", "check")[1]
    [line] = _refusals(out)
    assert "(scope[3] at line 4 is 5, " in line, line
    for place in ("scope[2]", "scope[4]", "scope[5]"):
        assert _said(out, place).endswith("the rules file is refused, so no value of it is in force"), out


# ---------- the narrow case, and only it, warns: one exclusion that names something, a plain note, a loss that widens ----

NAMING = "\nnaming:\n  functions: snake_case\n"


@pytest.mark.parametrize("beside", ["a-glob", "an-exclusion"])
@pytest.mark.parametrize("listed", [name for name in LISTS if name != "scope-under-detection"])
def test_one_exclusion_with_a_plain_note_is_a_warning(tmp_path, listed, beside):
    wrong = {}
    for note in ("'a note'", "", "5", "1.5", "true", "2026-12-24"):
        rules, place, line = _rules(listed, BESIDE[beside], f"'!docs/**': {note}")
        root = _lib(tmp_path / (note.strip("'") or "nothing"), rules)
        code, out = cli(root, "rules", "check")
        if code != 0 or _refusals(out) or f"{place} at line {line} is " not in _said(out, place):
            wrong[note] = (code, out)
        assert "rules_file" not in _check(root, "tools/r.py")[2]
    assert not wrong, wrong


def test_blanks_before_its_sign_make_no_difference(tmp_path):
    _one_warning(_lib(tmp_path, "scope:\n  - src/**\n  - ' !docs/**': notes\n"), "scope[2]", 3)


@pytest.mark.parametrize("listed, beside", [("scope-under-detection", "a-glob"), ("scope-under-detection", "an-exclusion"),
                                            ("scope-under-detection", "alone"), ("protect", "a-glob-that-leads-out"),
                                            ("protect", "an-exclusion-that-leads-out")])
def test_where_its_loss_does_more_than_widen_it_refuses(tmp_path, listed, beside):
    rules, place, line = _rules(listed, BESIDE[beside], "'!docs/**': notes")
    code, out = cli(_lib(tmp_path, rules), "rules", "check")
    [found] = _refusals(out)
    opening = REFUSAL if listed == "protect" else BY_THE_RULE
    assert code == 1 and found.startswith(f"{opening}{place} at line {line} is ") and found.endswith(RIGHT), out


def test_an_exclusion_that_takes_nothing_out_refuses_under_detection_and_claims_no_effect(tmp_path):
    """No directory old: its loss changes no evidence. The rule refuses it on every call alike, without a look at the
    project, so the line may not say that the gate would loosen (k1a3l-1)"""
    root = _python(tmp_path, DETECTED + "scope: ['src/**', {'!old/**': legacy}]\n")
    out = cli(root, "rules", "check")[1]
    [line] = _refusals(out)
    assert line.startswith(BY_THE_RULE + "scope[2] at line 3 is {'!old/**': legacy}, ") and "loosen" not in out, out
    assert "could change which rules reach which files" in line, line


@pytest.mark.parametrize("listed", ["scope", "files", "protect"])
def test_a_list_of_the_narrow_case_alone_is_wrong_as_a_whole(tmp_path, listed):
    root = _lib(tmp_path, _rules(listed, None, "'!docs/**': notes")[0])
    code, out = cli(root, "rules", "check")
    assert code == 1 and not _refusals(out) and "should be a non-empty list of glob patterns, ignored" in out, out
    assert "rules_file" not in _check(root, "lib/x.py")[2]


WHOLE = ["5", "{'src/a.go': the service}", "[]", "' , '"]


@pytest.mark.parametrize("scope", WHOLE)
def test_a_scope_wrong_as_a_whole_refuses_while_detection_reads_it(tmp_path, scope):
    """The designer's letter 4 (b) of 2026-12-24: "scope is also a gate input for language detection"; the condition "a
    whole-value mistake that widens coverage warns" is narrowed "to the combination where scope feeds
    detection". src/a.go passed before, since the two Java files made Java the primary language"""
    root = _go(tmp_path, f"{DETECTED}scope: {scope}{NAMING}")
    code, out = cli(root, "rules", "check")
    [line] = _refusals(out)
    assert code == 1 and line.startswith(BY_THE_RULE + "scope at line 3 is ") and "loosen" not in line, out
    assert ("scan.detect_by_files reads the project's languages from the files of the scope, so without a scope they "
            "would be read from every file") in line, line
    assert line.endswith("; a right value is a list of globs)"), line
    _refused_on_every_road(root, "src/a.go")


@pytest.mark.parametrize("head", ["", "scan:\n  detect_by_files: false\n", "language: go\n" + DETECTED],
                         ids=["not-set", "false", "the-language-is-named"])
@pytest.mark.parametrize("scope", WHOLE)
def test_the_twin_where_detection_does_not_read_it_it_is_an_error_and_the_file_in_force(tmp_path, scope, head):
    root = _go(tmp_path, f"{head}scope: {scope}\nsize:\n  max_function_lines: 10\n", {"src/b.py": GOOD})
    code, out = cli(root, "rules", "check")
    assert code == 1 and not _refusals(out), out
    assert "scope should be a non-empty list of glob patterns, ignored" in out, out
    assert "rules_file" not in _check(root, "src/a.go")[2]
    answer = json.loads(cli(root, "check", "src/b.py", "--format", "json")[1])
    assert answer["thresholds"]["max_function_lines"] == 10, answer["thresholds"]  # the rest of the file, in force


def test_a_language_the_caller_names_does_not_lift_the_refusal(tmp_path):
    """k1a3n-x1: nothing is detected in such a call, and the file is refused all the same: it is judged alone, so that it
    is refused or not on every call alike"""
    root = _go(tmp_path, f"{DETECTED}scope: 5\n")
    code, out = cli(root, "check", "src/a.go", "--language", "go", "--format", "json")
    assert code == 1 and "rules_file" in [found["type"] for found in json.loads(out)["violations"]], out
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert "A language named by the caller (`--language`, `HEADRACE_LANGUAGE`, the Python API) stops the detection" in text


def test_of_two_dropped_exclusions_the_one_that_closes_the_project_is_named(tmp_path):
    items = "    - '../shared/**'\n    - '!../docs/**': theirs\n    - '!docs/**': notes\n"
    code, out = cli(_python(tmp_path, OPINION + items), "rules", "check")
    [line] = _refusals(out)
    assert code == 1 and "(second_opinion.protect[3] at line 6 is " in line, out


def test_an_exclusion_that_excluded_nothing_is_not_said_to_cover_more(tmp_path):
    items = "    - '../shared/**'\n    - '!../docs/**': notes\n"
    out = cli(_python(tmp_path, OPINION + items), "rules", "check")[1]
    assert "covers more than written" not in out, out
    assert "so second_opinion.protect can cover more than written" in _said(out, "second_opinion.protect[2]"), out


@pytest.mark.parametrize("case", ["protect", "scope"])
def test_pre_commit_and_check_base_refuse_too(tmp_path, case):
    root = _python(tmp_path, PROTECT) if case == "protect" else _go(tmp_path, DETECTED + SCOPE)
    rel = "src/a.py" if case == "protect" else "src/a.go"
    shutil.rmtree(root / ".git")
    named = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.com",
             "-c", "commit.gpgsign=false"]
    for argv in (["init", "-q"], ["add", ".headrace"], ["commit", "-q", "-m", "rules"]):
        subprocess.run([*named, *argv], check=True, capture_output=True)
    code, out = cli(root, "check", ".", "--base", "HEAD", "--format", "json")
    assert code == 1 and "rules_file" in [found["type"] for found in json.loads(out)["violations"]], out
    subprocess.run([*named, "add", rel], check=True, capture_output=True)
    code, out = cli(root, "pre-commit", "--staged")
    assert code == 1 and "cannot be loaded" in out, out


# ---------- the text after an exclusion's colon: like a pattern it refuses, any other is a note and said to be one -----

NOTE_READ = ("; the text after the colon ({text}) was read as a note and is no item of {key}: write it as an item of its "
             "own if it was meant as one; ")
LIKE_A_PATTERN = (", an exclusion with a text after its colon that looks like a pattern (it holds *, ?, [ or /), which may "
                  "be an item of its own, and one wrong item refuses the rules file; a right value is the pattern as an "
                  "item of its own, ")
OR_A_NOTE = LIKE_A_PATTERN + "or a note without those marks)"
NO_NOTE = LIKE_A_PATTERN + "and the exclusion alone, without a note after it)"


def _a_note_is_right(listed, beside):
    """Whether the same exclusion with a plain note is a warning: not in the scope that detection reads, not in a protect
    that it alone closes, and not where nothing else stays in the list"""
    alone_closes = listed == "protect" and beside.endswith("that-leads-out")
    return listed != "scope-under-detection" and not alone_closes and beside != "alone"


@pytest.mark.parametrize("beside", BESIDE)
@pytest.mark.parametrize("listed", LISTS)
def test_a_text_that_looks_like_a_pattern_refuses(tmp_path, listed, beside):
    """The designer's letter 1 (b2) of 2026-12-24, "with marks `*`, `?`, `[` and `/`": the text can be a lost inclusion.
    A note such as `see docs/old` is refused too, the cost he names"""
    not_refused = {}
    end = OR_A_NOTE if _a_note_is_right(listed, beside) else NO_NOTE
    texts = ("'lib/**'", "'*'", "'lib?'", "'[ab]'", "lib/x.py", "see docs/old", "generated by hand?")
    for number, text in enumerate(texts):
        rules, place, line = _rules(listed, BESIDE[beside], f"'!docs/**': {text}")
        root = _lib(tmp_path / str(number), rules)
        code, out = cli(root, "rules", "check")
        found = _refusals(out)
        if code != 1 or len(found) != 1 or not found[0].startswith(f"{BY_THE_RULE}{place} at line {line} is ") \
                or not found[0].endswith(end):
            not_refused[text] = (code, out)
    assert not not_refused, not_refused


@pytest.mark.parametrize("rules, line", [("scope: ['src/**', '!src/old/**': 'lib/**']\n", 1),
                                         ("scope:\n  - src/**\n  - '!src/old/**': lib/**\n", 3)], ids=["flow", "block"])
def test_his_example_refuses_on_every_road(tmp_path, rules, line):
    root = _lib(tmp_path, rules)
    [found] = _refusals(cli(root, "rules", "check")[1])
    assert found.startswith(f"{BY_THE_RULE}scope[2] at line {line} is {{'!src/old/**': lib/**}}, "), found
    _refused_on_every_road(root, "lib/x.py")
    assert safe_write_file("lib/x.py", GOOD, str(root))["action"] == "rejected"


@pytest.mark.parametrize("listed, beside", [("scope-under-detection", "a-glob"), ("protect", "a-glob-that-leads-out"),
                                            ("scope", "a-glob")])
def test_the_right_value_a_pattern_s_refusal_names_is_not_refused(tmp_path, listed, beside):
    """k1a3n-1: a person who does what the line says meets no second refusal"""
    kept, (head, pad, _key, _line) = BESIDE[beside], LISTS[listed]
    rules = f"{head}{pad}- {kept}\n{pad}- '!docs/**': "
    [line] = _refusals(cli(_lib(tmp_path / "wrong", rules + "see docs/old\n"), "rules", "check")[1])
    noted = _refusals(cli(_lib(tmp_path / "noted", rules + "see old docs\n"), "rules", "check")[1])
    assert line.endswith(NO_NOTE if noted else OR_A_NOTE), (line, noted)
    assert bool(noted) == (listed != "scope"), noted
    apart = f"{head}{pad}- {kept}\n{pad}- '!docs/**'\n{pad}- 'lib/**'\n"
    assert cli(_lib(tmp_path / "apart", apart), "rules", "check")[0] == 0


@pytest.mark.parametrize("text", ["scratch", "docs", "third party, kept as it came"])
def test_any_other_text_is_a_note_and_said_to_be_no_item(tmp_path, text):
    """`docs` is the limit he states: a bare word is read as a note, though it may have been meant as an item"""
    root = _lib(tmp_path, f"scope:\n  - src/**\n  - '!src/old/**': {text}\n")
    _one_warning(root, "scope[2]", 3)
    said = _said(cli(root, "rules", "check")[1], "scope[2]")
    assert NOTE_READ.format(text=f"'{text}'", key="scope") in said, said
    assert said.endswith("the rules file is in force with the rest of scope"), said


@pytest.mark.parametrize("listed, beside, end", [
    ("files", "a-glob", "the rules file is in force with the rest of second_opinion.files"),
    ("protect", "a-glob", "the rules file is in force with the rest of second_opinion.protect"),
    ("protect-no-opinion", "a-glob", "no second opinion is named, so second_opinion.protect has no effect"),
    ("scope", "alone", "no item of scope is left"),
])
def test_so_it_is_in_every_list_and_however_the_line_ends(tmp_path, listed, beside, end):
    rules, place, _ = _rules(listed, BESIDE[beside], "'!docs/**': docs")
    said = _said(cli(_lib(tmp_path, rules), "rules", "check")[1], place)
    assert NOTE_READ.format(text="'docs'", key=LISTS[listed][2]) + end in said, said


def test_so_it_is_in_a_file_refused_for_another_mistake(tmp_path):
    rules = "scope:\n  - src/**\n  - '!src/old/**': docs\nsize:\n  severity: loud\n"
    said = _said(cli(_lib(tmp_path, rules), "rules", "check")[1], "scope[2]")
    assert NOTE_READ.format(text="'docs'", key="scope") + "the rules file is refused, so no value of it is in force" in said


@pytest.mark.parametrize("note", ["5", "true", "", "' '"])
def test_the_twin_a_note_that_is_no_text_is_not_named(tmp_path, note):
    said = _said(cli(_lib(tmp_path, f"scope:\n  - src/**\n  - '!src/old/**': {note}\n"), "rules", "check")[1], "scope[2]")
    assert "after the colon" not in said, said


@pytest.mark.parametrize("length, shown", [(48, "a" * 48), (49, "a" * 45 + "...")])
def test_the_text_is_cut_by_the_one_width_of_a_quoted_name(tmp_path, length, shown):
    """visible.bounded_names, 48 characters with ... counted in them (k1a3j-x2)"""
    from headrace.visible import NAMES_IN_A_SENTENCE_CHARS
    assert NAMES_IN_A_SENTENCE_CHARS == 48
    said = _said(cli(_lib(tmp_path, f"scope:\n  - src/**\n  - '!src/old/**': {'a' * length}\n"), "rules", "check")[1],
                 "scope[2]")
    assert f"; the text after the colon ('{shown}') was read as a note" in said, said


def test_a_control_character_of_the_text_is_written_as_an_escape_once(tmp_path):
    rules = 'scope:\n  - src/**\n  - "!src/old/**": "a\\u001b b\\nc"\n'
    said = _said(cli(_lib(tmp_path, rules), "rules", "check")[1], "scope[2]")
    assert "; the text after the colon ('a\\x1b b\\nc') was read as a note" in said, said


def test_the_words_of_a_dropped_item_are_never_those_of_an_exclusion():
    """k1a3k-4: what is built for an item that is no exclusion is true of it, shown or not"""
    from headrace.config_scope import normalize_scope
    said = []
    normalize_scope(["src/**", 5, None, {"!docs/**": "notes"}], said.append)
    assert ["an exclusion" in str(message) for message in said[1:]] == [False, True], said
    assert not [message for message in said if "None" in str(message)], said


def test_config_md_says_that_the_text_after_the_colon_is_no_item():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert ("`the text after the colon (<text>) was read as a note and is no item of <key>: write it as an item of its "
            "own if it was meant as one`") in text
    assert "a text longer than 48 characters is cut, with `...` counted in the 48" in text
    assert "a bare word such as `docs` is read as a note, though it may have been meant as an item" in text  # his limit
