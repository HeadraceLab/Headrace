"""The kinds of refusal of a rules file, the code's against the documents' (the lead's ruling of 2026-12-24 on the looks
k1a3l-1, -2 and -x1). The code holds them as data beside the place that decides (config_not_read.REFUSAL_KINDS,
refusal_kind), and CONFIG.md has ONE list of them ("What refuses a rules file", section 1). What this file holds: a kind
the code knows and the list does not name fails here, and so does an opening the two give differently. An extra, and no
more than that: a search for some phrasings that named a part of the kinds elsewhere; other words pass it."""
import ast
import json
import re
from pathlib import Path

import _changelog
from conformance.entry_calls import cli

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "headrace"
SHARED, FAMILY = ".headrace/rules.yaml", ".headrace/rules.python.yaml"
OPINION = "second_opinion:\n  command: [tools/review]\n"
# kind -> (the rules files that show it, the file refused, the start of the reason)
EXAMPLES = {
    "wrong value": ({SHARED: "size:\n  severity: loud\n"}, SHARED, "size.severity at line 2 is 'loud'; "),
    "exclusion that opens": ({SHARED: OPINION + "  protect: ['../shared/**', {'!docs/**': notes}]\n"}, SHARED,
                             "second_opinion.protect[2] at line 3 is "),
    "wrong item": ({SHARED: "scope: ['src/**', null]\n"}, SHARED, "scope[2] at line 1 is null"),
    "exclusion of the evidence": ({SHARED: "scan: {detect_by_files: true}\nscope: ['src/**', {'!old/**': legacy}]\n"},
                                  SHARED, "scope[2] at line 2 is {'!old/**': legacy}, "),
    "evidence wrong as a whole": ({SHARED: "scan: {detect_by_files: true}\nscope: 5\n"}, SHARED,
                                  "scope at line 2 is 5, "),
    "misplaced key": ({SHARED: "version: 1\n", FAMILY: "scope: ['src/**']\n"}, FAMILY, "scope at line 1 is "),
}


def _kinds():
    from headrace.config_not_read import REFUSAL_KINDS
    return REFUSAL_KINDS


def _refusals(root, files):
    for name, text in {".git/HEAD": "", "src/a.py": "def f():\n    return 1\n", **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return [line for line in cli(root, "rules", "check")[1].splitlines()
            if line.startswith("error: rules file cannot be")]


def test_each_kind_refuses_in_its_own_opening(tmp_path):
    kinds = _kinds()
    assert set(EXAMPLES) == set(kinds)
    for number, (name, (files, refused, reason)) in enumerate(EXAMPLES.items()):
        [line] = _refusals(tmp_path / str(number), files)
        opening = "error: " + kinds[name].words.format(path=refused, reason="\0").split("\0")[0]
        assert line.startswith(opening + reason), (name, line)


def test_an_opening_claims_an_effect_only_where_one_was_judged():
    """"Write the effect, not a label" (the designer's words): by the key's column, or by a comparison of the list with and
    without the exclusion; the scope that detection reads is a rule about the file, and nothing of the project is asked
    (k1a3l-1)"""
    claiming = {name for name, kind in _kinds().items() if "would loosen the gate" in kind.words}
    assert claiming == {"wrong value", "exclusion that opens"}


def test_every_kind_a_site_names_is_in_the_table_and_every_kind_has_its_site():
    from headrace import config_keys
    named = {kind for kind, _reason in config_keys.EXCLUSION_LOST.values()}
    for path in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "wrong":
                named |= {getattr(config_keys, word.value.id) for word in node.keywords
                          if word.arg == "refusal" and hasattr(config_keys, getattr(word.value, "id", ""))}
    assert named | {config_keys.WRONG_VALUE} == set(_kinds())  # a wrong value is named by the key's column, by no site


def test_a_shared_key_with_a_null_in_family_rules_refuses_nothing(tmp_path):
    """A null is not written (k1a3m-x1), and the entry of the list says so"""
    assert not _refusals(tmp_path, {SHARED: "version: 1\n", FAMILY: "scope:\n"})
    [entry] = [rest for name, rest in _list() if name == _kinds()["misplaced key"].listed]
    assert "`null`" in entry, entry


def test_a_wrong_value_of_the_enforcement_section_is_no_refusal_of_the_rules_file(tmp_path):
    """The rest of the file stays in force, and the enforcement configuration is the one that cannot be loaded, in words
    of its own (k1a3m-1); the paragraph below the list names them"""
    rules = ("enforcement:\n  rules:\n    - check_type: pre-write\n      threshold: high\n"
             "size:\n  max_function_lines: 10\n")
    assert not _refusals(tmp_path, {SHARED: rules})
    opening = "enforcement layer configuration cannot be loaded, a mistake in it would loosen the gate, "
    assert [line for line in cli(tmp_path, "rules", "check")[1].splitlines() if line.startswith("error: " + opening)]
    answer = json.loads(cli(tmp_path, "check", "src/a.py", "--format", "json")[1])
    assert [found["type"] for found in answer["violations"]].count("rules_file") == 1, answer["violations"]
    assert answer["thresholds"]["max_function_lines"] == 10, answer["thresholds"]
    section = (ROOT / "CONFIG.md").read_text(encoding="utf-8").split(HEADING, 1)[1].split("\n### ", 1)[0]
    assert "the rest of the rules file stays in force" in section and f"`{opening}<" in section, section


# ---------- the documents ----------

HEADING = "### What refuses a rules file\n"


def _list():
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    assert text.count(HEADING) == 1
    section = text.split(HEADING, 1)[1].split("\n### ", 1)[0]
    return re.findall(r"^- \*\*(.+?)\*\*(.*)$", section, re.M)


def test_the_one_list_of_config_md_names_every_kind_with_its_opening():
    listed = _list()
    assert [name for name, _ in listed] == [kind.listed for kind in _kinds().values()]
    for (name, rest), kind in zip(listed, _kinds().values()):
        opening = kind.words.format(path="<rules file>", reason="<reason>")
        assert f"`{opening}`" in rest, name


def test_an_extra_the_phrasings_that_named_some_of_the_kinds_are_gone():
    """A sentence that names one kind, or two, is behind the code as soon as there is another. This finds the phrasings
    the looks met and no other. Aside: config_enforcement, whose configuration is refused for a wrong value alone"""
    says = re.compile(r"because a mistake in it would loosen|a mistake in it would loosen the gate,? or |"
                      r"one item of a list is wrong|refusal: a wrong value of a key that loosens")
    texts = {name: (ROOT / name).read_text(encoding="utf-8") for name in ("CONFIG.md", "docs/GUIDE.md", "docs/API.md")}
    texts["docs/CHANGELOG.md"] = _changelog.since("internal 0.1.3")
    texts.update((path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8")) for path in SRC.rglob("*.py")
                 if path.name != "config_enforcement.py")
    found = [(name, match.group()) for name, text in texts.items() for match in says.finditer(" ".join(text.split()))]
    assert not found, found


def test_the_row_of_the_finding_does_not_go_by_the_key_s_column_alone():
    """A wrong item of scope refuses, though the column of scope says that it tightens (k1a3l-x1)"""
    text = (ROOT / "CONFIG.md").read_text(encoding="utf-8")
    [row] = [line for line in text.splitlines() if line.startswith("| `rules_file` |")]
    assert '"What refuses a rules file"' in row and "where its key tightens" not in row, row
