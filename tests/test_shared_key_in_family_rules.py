"""A key of the shared rules written in family rules refuses the file that holds it, whatever its value (the
designer's letter 3 (b) of 2026-12-23: "(b) is the structural case, the effect table is the value
case"; his letter 6 of 2026-12-22, "a key of the shared rules written in a family file refuses that file"). Nothing of
the shared file's values decides it; a second_opinion that names neither a command nor the blocking switch is refused
like every other such key (:62). The refusal names the key, says it is read in the shared rules only, and gives the
two ways out (remove it here, or write it there), with no fallback words for a value that is not in force.

And his Ruled 4: a non-string EXCLUSION item of scope, second_opinion.files or second_opinion.protect
is said and dropped, as it only widens coverage; the line names the dropped item and its place, and says which level
is in effect; every other wrong item still refuses, a non-string INCLUSION item and any item whose loss would leave
files out. A test for each clause."""
import json

import pytest
import yaml

from conformance.entry_calls import cli
from headrace.config_keys import FAMILY_SECTIONS, children, family_keys

# A structural refusal claims no effect (k1a3d-1): the key, "read in the shared rules only", the two ways out
MISPLACED = "error: rules file cannot be loaded: "
# So does the refusal of one wrong item of a list: the rule refuses it, whatever its loss would do (k1a3k-2)
BY_THE_RULE = MISPLACED
REFUSAL = "error: rules file cannot be loaded"  # either


def read_there(path) -> str:
    """The end of the refusal of path: where in the shared rules file the key belongs (k1a3d-4)"""
    section, _, rest = path.partition(".")
    where = f"under {section} in" if rest else "at the top level of"
    return ("which is read in the shared rules only; a right value is nothing here: remove it from the family rules, "
            f"or write it {where} the shared rules file)")
# Every key of the shared rules family rules can hold by mistake, from the table of keys, with a value written there
SHARED_KEYS = sorted({name for name in children("") if name not in FAMILY_SECTIONS}
                     | {f"{section}.{name}" for section in FAMILY_SECTIONS for name in children(section)
                        if name not in family_keys(section)})
SAMPLES = {
    "version": 1, "project": "x", "layers": [{"name": "views", "pattern": "src/views/**"}],
    "enforcement": {"enabled": True}, "scope": ["src/**"], "exemptions": [{"pattern": "gen/**", "reason": "generated"}],
    "overrides": [{"pattern": "x/**", "max_file_lines": 3}], "forbidden_packages": ["requests"],
    "import_roots": ["."], "installed_names": ["redis"],
    "scan": {"js_workspaces": False}, "language": "python", "baseline": {"enabled": True},
    "languages": {"python": {}}, "second_opinion": {"protect": ["tools/**"]}, "size.max_score": 50,
    "size.overrides": [{"pattern": "x/**", "max_file_lines": 3}], "duplication.max_score": 50,
    "duplication.content": {"enabled": False}, "dependency_cycles.layers": False,
}


def _nested(path, value):
    head, _, rest = path.partition(".")
    return {head: _nested(rest, value) if rest else value}


def _project(root, files):
    for name, text in {".git/HEAD": "", "app.py": "def f():\n    return 1\n", "src/a.py": "def g():\n    return 2\n",
                       **files}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _refusals(root):
    return [line for line in cli(root, "rules", "check")[1].splitlines() if line.startswith(REFUSAL)]


def test_every_key_of_the_shared_rules_has_a_sample():
    assert set(SAMPLES) == set(SHARED_KEYS), sorted(set(SAMPLES) ^ set(SHARED_KEYS))


@pytest.mark.parametrize("in_force", [False, True], ids=["alone", "beside-the-same-value-in-force"])
@pytest.mark.parametrize("path", SHARED_KEYS)
def test_a_shared_key_in_a_family_file_refuses_it_whatever_its_value(tmp_path, path, in_force):
    """Refused beside the very value in force too: nothing of the shared file's values decides it"""
    shared = {"version": 1, **(_nested(path, SAMPLES[path]) if in_force and path != "version" else {})}
    root = _project(tmp_path, {".headrace/rules.yaml": yaml.safe_dump(shared),
                               ".headrace/rules.python.yaml": yaml.safe_dump(_nested(path, SAMPLES[path]))})
    found = _refusals(root)
    assert [line for line in found if line.startswith(f"{MISPLACED}.headrace/rules.python.yaml ({path} at line ")
            and line.endswith(read_there(path))], found
    # a file inside every sample scope (src/**): a file outside the shared scope stays outside the rules (CONFIG.md)
    answer = json.loads(cli(root, "check", "src/a.py", "--format", "json")[1])
    assert [v["type"] for v in answer["violations"]].count("rules_file") == 1, answer["violations"]


@pytest.mark.parametrize("path", ["layers", "duplication.content", "scan", "second_opinion", "import_roots", "installed_names"])
def test_in_a_languages_entry_it_refuses_the_rules_file(tmp_path, path):
    root = _project(tmp_path, {".headrace/rules.yaml": yaml.safe_dump({"languages": {"python": _nested(path,
                                                                                                    SAMPLES[path])}})})
    assert [line for line in _refusals(root) if line.startswith(f"{MISPLACED}.headrace/rules.yaml (languages.python."
                                                                f"{path} at line ")]


@pytest.mark.parametrize("beside", [False, True], ids=["no-family-file", "beside-a-family-file"])
def test_a_languages_entry_a_family_file_sets_aside_is_judged_too(tmp_path, beside):
    """k1a3d-2: nothing of one file's validity turns on whether another file exists: the rules file is
    refused for the shared key of its languages entry, with or without rules.python.yaml beside it"""
    files = {".headrace/rules.yaml": "languages:\n  python:\n    size:\n      max_file_lines: 300\n    layers:\n"
                                     "      - name: views\n        pattern: src/views/**\n"}
    if beside:
        files[".headrace/rules.python.yaml"] = "size:\n  max_file_lines: 200\n"
    found = _refusals(_project(tmp_path, files))
    assert [line for line in found if line.startswith(f"{MISPLACED}.headrace/rules.yaml (languages.python.layers at "
                                                      "line 5 is ")], found


def test_no_fallback_words_for_a_value_that_is_not_in_force(tmp_path):
    """A wrong value inside such a key is not read, so no reader's fallback words are said for it: the
    key's refusal alone"""
    root = _project(tmp_path, {".headrace/rules.python.yaml": "scan:\n  js_workspaces: 'yes'\n"
                                                              "duplication:\n  content:\n    severity: [error]\n"})
    out = cli(root, "rules", "check")[1]
    assert "using the default value" not in out and "section in effect" not in out, out
    assert [line for line in out.splitlines() if line.startswith(MISPLACED + ".headrace/rules.python.yaml (scan at line ")]
    assert "would loosen the gate" not in out, out  # k1a3d-1: a structural refusal claims no effect


def test_a_second_opinion_that_names_neither_command_nor_the_switch_is_refused_too(tmp_path):
    """No exception for a section that names no opinion, beside a shared opinion or none"""
    for shared in ("version: 1\n", "second_opinion:\n  command: [tools/review]\n"):
        root = _project(tmp_path / str(len(shared)), {".headrace/rules.yaml": shared,
                                                       ".headrace/rules.python.yaml": "second_opinion:\n  protect:\n"
                                                                                      "    - tools/**\n"})
        assert [line for line in _refusals(root) if "(second_opinion at line " in line], shared


def test_the_third_look_s_protect_beside_a_shared_opinion_is_refused(tmp_path):
    """k1a3c-2: a family protect that closes more than the shared one, beside it, was loaded; it is refused now"""
    root = _project(tmp_path, {".headrace/rules.yaml": "second_opinion:\n  command: [tools/review]\n  protect:\n"
                                                       "    - 'src/**'\n    - '!src/gen/**'\n",
                               ".headrace/rules.python.yaml": "second_opinion:\n  command: [tools/review]\n"
                                                              "  protect:\n    - 'src/**'\n"})
    assert [line for line in _refusals(root) if "(second_opinion at line " in line]


def test_a_null_counts_as_not_written_and_is_said_not_refused(tmp_path):
    """The loader's rule for a null section (CONFIG.md, section 1): not written; said as not read, the file in force"""
    root = _project(tmp_path, {".headrace/rules.yaml": "version: 1\n", ".headrace/rules.python.yaml": "layers:\n"})
    out = cli(root, "rules", "check")[1]
    assert not [line for line in out.splitlines() if line.startswith(REFUSAL)], out
    assert "layers is shared by every language and is read from the shared rules only, ignored; no layers are " \
           "configured, so the layer dependency check is off" in out, out


# ---------- Ruled 4: an exclusion item that is no string, a test for each clause ----------

BIG = "def big():\n" + "".join(f"    x{i} = {i}\n" for i in range(30)) + "    return 0\n"
EXCLUSION = "scope:\n  - src/**\n  - '!src/gen/**'\n  - '!src/tmp/**': scratch\nsize:\n  max_function_lines: 10\n"


def test_ruled_4_the_dropped_exclusion_item_is_named_with_its_place(tmp_path):
    root = _project(tmp_path, {".headrace/rules.yaml": EXCLUSION, "src/tmp/x.py": BIG})
    out = cli(root, "rules", "check")[1]
    assert not [line for line in out.splitlines() if line.startswith(REFUSAL)], out
    [line] = [line for line in out.splitlines() if "scope[3] at line 4 is " in line]
    assert "!src/tmp/**" in line and "an exclusion that is no glob, dropped" in line, line
    assert line.startswith("warning: "), line  # k1a3d-5: said at the level a warning has


def test_ruled_4_only_exclusions_dropped_is_warnings_only_and_exit_0(tmp_path):
    """k1a3e-1 (the lead's ruling): where every dropped item is an exclusion, rules check says warnings only, each
    naming its item, and exits 0 ("so warn and drop it"); no general line at error level"""
    rules = ("scope:\n  - src/**\n  - '!src/tmp/**': scratch\n  - '!src/old/**': legacy\n"
             "size:\n  max_function_lines: 10\n")
    code, out = cli(_project(tmp_path, {".headrace/rules.yaml": rules, "src/tmp/x.py": BIG}), "rules", "check")
    assert code == 0, out
    assert "non-string or empty items in scope ignored" not in out, out
    for place, line in (("scope[2]", 3), ("scope[3]", 4)):
        assert [row for row in out.splitlines() if row.startswith("warning: ") and f"{place} at line {line} is " in row], out


@pytest.mark.parametrize("item", ["- ' '", "-", "- '!'", "- '!': a note"])
def test_ruled_4_the_twin_a_dropped_item_that_is_no_such_exclusion_refuses(tmp_path, item):
    """"Keep refusal for every other wrong item": one that names no file too; the exclusion beside it is
    named, as a warning, with the level in effect"""
    rules = f"scope:\n  - src/**\n  {item}\n  - '!src/tmp/**': scratch\n"
    root = _project(tmp_path, {".headrace/rules.yaml": rules, "src/tmp/x.py": BIG})
    out = cli(root, "rules", "check")[1]
    assert [line for line in _refusals(root) if line.startswith(BY_THE_RULE + ".headrace/rules.yaml (scope[2] at line 3 is ")]
    assert [row for row in out.splitlines() if row.startswith("warning: ") and "scope[3] at line 4 is " in row
            and row.endswith("the rules file is refused, so no value of it is in force")], out


def test_ruled_4_every_dropped_item_is_named_with_its_place(tmp_path):
    """k1a3d-3: not the first alone"""
    rules = "scope:\n  - src/**\n  - '!gen/**'\n  - '!src/tmp/**': scratch\n  - '!src/old/**': legacy\n"
    out = cli(_project(tmp_path, {".headrace/rules.yaml": rules}), "rules", "check")[1]
    assert not [line for line in out.splitlines() if line.startswith(REFUSAL)], out
    for place, line in (("scope[3]", 4), ("scope[4]", 5)):
        assert [row for row in out.splitlines() if f"{place} at line {line} is " in row], (place, out)


def test_ruled_4_the_line_says_which_level_is_in_effect(tmp_path):
    root = _project(tmp_path, {".headrace/rules.yaml": EXCLUSION, "src/tmp/x.py": BIG})
    out = cli(root, "rules", "check")[1]
    [line] = [line for line in out.splitlines() if "scope[3] at line 4 is " in line]
    assert line.endswith("the rules file is in force with the rest of scope"), line
    answer = json.loads(cli(root, "check", "src/tmp/x.py", "--format", "json")[1])
    assert "rules_file" not in [v["type"] for v in answer["violations"]], answer["violations"]
    assert [v for v in answer["violations"] if v["type"] == "size" and "exceeds 10 lines" in v["message"]], answer


@pytest.mark.parametrize("item", ["5", "'lib/**': the library", "[a, b]"])
def test_ruled_4_a_non_string_inclusion_item_still_refuses(tmp_path, item):
    root = _project(tmp_path, {".headrace/rules.yaml": f"scope:\n  - src/**\n  - {item}\n"})
    assert [line for line in _refusals(root) if line.startswith(BY_THE_RULE + ".headrace/rules.yaml (scope[2] at line ")]


@pytest.mark.parametrize("key", ["files", "protect"])
def test_ruled_4_in_the_second_opinion_an_exclusion_item_warns_and_an_inclusion_item_refuses(tmp_path, key):
    """Any wrong item whose loss would leave files out still refuses; an exclusion only widens what is asked or closed"""
    head = f"second_opinion:\n  command: [tools/review]\n  {key}:\n    - 'src/**'\n"
    root = _project(tmp_path / "x", {".headrace/rules.yaml": head + "    - '!src/gen/**': generated\n"})
    out = cli(root, "rules", "check")[1]
    assert not [line for line in out.splitlines() if line.startswith(REFUSAL)], out
    assert [line for line in out.splitlines() if f"second_opinion.{key}[2] at line 5 is " in line], out
    root = _project(tmp_path / "i", {".headrace/rules.yaml": head + "    - 5\n"})
    assert [line for line in _refusals(root) if f"(second_opinion.{key}[2] at line 5 is 5, " in line]


# ---------- 11 (b): a refused family file brings back no languages entry it set aside (k1a3-1) ----------

SIX_TS = "export class Six {\n" + "".join(f"  m{i}(): number {{ return {i}; }}\n" for i in range(6)) + "}\n"


def test_a_refused_family_file_lends_no_class_limit_of_the_entry_it_set_aside(tmp_path):
    root = _project(tmp_path, {".headrace/rules.yaml": "language: [typescript, python]\nlanguages:\n  js:\n    size:\n"
                                                       "      max_class_methods: 3\n",
                               ".headrace/rules.js.yaml": "size:\n  severity: loud\n", "web/six.ts": SIX_TS})
    answer = json.loads(cli(root, "check", "web/six.ts", "--format", "json")[1])
    assert answer["thresholds"]["max_class_methods"] is None, answer["thresholds"]
    assert not [v for v in answer["violations"] if v["type"] == "size" and "exceeds 3 methods" in v["message"]]


def test_a_protect_exclusion_item_where_no_opinion_is_named_is_said_with_its_place(tmp_path):
    """k1a3d-8: protect beside no opinion closes nothing; its dropped exclusion item is still named, as a warning"""
    root = _project(tmp_path, {".headrace/rules.yaml": "second_opinion:\n  protect:\n    - 'tools/**'\n"
                                                       "    - '!tools/gen/**': generated\n"})
    out = cli(root, "rules", "check")[1]
    assert not [line for line in out.splitlines() if line.startswith(REFUSAL)], out
    assert [line for line in out.splitlines() if line.startswith("warning: ")
            and "second_opinion.protect[2] at line 4 is " in line], out


def test_beside_a_refused_shared_file_a_family_file_that_is_read_stays_in_force(tmp_path):
    """k1a3d-7: a refused rules file is in force nowhere; a family file that is read stays in force over the built-in
    state, and the thresholds name it as the source of what it sets"""
    root = _project(tmp_path, {".headrace/rules.yaml": "size:\n  severity: loud\n",
                               ".headrace/rules.js.yaml": "size:\n  max_class_methods: 5\n", "web/six.ts": SIX_TS})
    answer = json.loads(cli(root, "check", "web/six.ts", "--format", "json")[1])
    thresholds = answer["thresholds"]
    assert thresholds["max_class_methods"] == 5, thresholds
    assert ".headrace/rules.js.yaml" in str((thresholds.get("sources") or {}).get("max_class_methods",
                                                                                   thresholds.get("source"))), thresholds
    assert [v["type"] for v in answer["violations"]].count("rules_file") == 1, answer["violations"]
