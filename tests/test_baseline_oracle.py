"""The oracle of rule 2.1 of the design "what the baseline takes a finding to be" (ruling 1): a duplicate body is the
function that has it. A baseline is taken of a generated project of copies; then a change that alters no finding of
the functions that remain (a new copy that sorts first, one of three copies deleted, a partner renamed, a file left
out of the checks, a copy's file deleted); then check <dir>, the API, the MCP tools and pre-commit report no finding
of those functions as new, and as fixed exactly the entries of the functions that no longer have a partner or no
longer exist. Generated per language family; without the tree-sitter extra the languages it measures hold no
duplicate body, and the oracle holds on what is found. The rows of section 1 of the design are held on its trial
projects (Python)."""
import json

import pytest

from _size_limits import FUNCTION, over

from _baseline_oracle import (FAMILIES, LANGUAGES, check_json, counts, entries, finds_bodies, not_known,
                              pre_commit_untagged, take_baseline, tool_findings, write_file, write_project)

# Three copies of body 0 in three files, two functions of one name (first_one) with different bodies, a group of two
# copies inside one file (twin_a, twin_b), a pair of body 1 in two files, and a function without a partner
BASE = {"alpha": [("first_one", 0), ("lone_one", 3)], "beta": [("second_one", 0), ("first_one", 1)],
        "gamma": [("third_one", 0), ("twin_a", 2), ("twin_b", 2)], "delta": [("fourth_one", 1)]}


def _add_copy_first(root, language):
    """A fourth copy of body 0 in a file that sorts before every other: only its own findings are new"""
    write_file(root, language, "aaa", [("zeroth_one", 0)])
    return (lambda file, message: "/aaa." in file), (lambda entry: False)


def _delete_one_of_three(root, language):
    """second_one, one of the three copies of body 0, is deleted: its entry is fixed, nothing else changes"""
    write_file(root, language, "beta", [("first_one", 1)])
    return (lambda file, message: False), (lambda entry: "second_one" in entry["subject"])


def _rename_a_partner(root, language):
    """second_one is renamed: the old name's entries are fixed, the new name's findings are new, nothing else"""
    write_file(root, language, "beta", [("renamed_one", 0), ("first_one", 1)])
    return (lambda file, message: "renamed_one" in message), (lambda entry: "second_one" in entry["subject"])


def _delete_a_file(root, language):
    """alpha is deleted: its entries are fixed, and so is the duplicate name of the other first_one"""
    (root / FAMILIES[language].path("alpha")).unlink()
    return (lambda file, message: False), (
        lambda entry: "/alpha." in entry["file"] or (entry["type"] == "duplication" and "first_one" in entry["subject"]))


def _leave_out(how):
    def change(root, language):
        """gamma is left out of the checks: the other copies of body 0 keep each other, nothing is new or fixed"""
        pattern = FAMILIES[language].path("gamma")
        rules = root / ".headrace" / "rules.yaml"
        if how == "ignore_patterns":
            (root / ".headrace" / "enforcement.json").write_text(
                json.dumps({"enforcement": {"ignore_patterns": [pattern]}}), encoding="utf-8")
        elif how == "exemption":
            rules.write_text(rules.read_text(encoding="utf-8") + f'exemptions:\n  - pattern: "{pattern}"\n'
                             "    reason: left out\n", encoding="utf-8")
        else:
            others = "".join(f'  - "{FAMILIES[language].path(stem)}"\n' for stem in ("alpha", "beta", "delta"))
            rules.write_text(rules.read_text(encoding="utf-8") + "scope:\n" + others, encoding="utf-8")
        return (lambda file, message: False), (lambda entry: False)
    return change


CHANGES = {"a copy that sorts first": _add_copy_first, "one of three copies deleted": _delete_one_of_three,
           "a partner renamed": _rename_a_partner, "a file deleted": _delete_a_file,
           "left out by ignore_patterns": _leave_out("ignore_patterns"),
           "left out by an exemption": _leave_out("exemption"), "left out by the scope": _leave_out("scope")}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", sorted(CHANGES))
def test_a_change_of_the_copies_makes_no_unchanged_finding_new_or_fixed(language, name, tmp_path, monkeypatch,
                                                                         capsys):
    root = write_project(tmp_path / "p", language, BASE)
    take_baseline(monkeypatch, capsys, root)
    before = entries(root)
    bodies = [entry for entry in before if entry["type"] == "duplicate_content"]
    assert len(bodies) == (7 if finds_bodies(language) else 0), bodies  # every copy has its entry where bodies are found
    assert all(entry["subject"].count("'") == 2 for entry in bodies), bodies  # function 'X', no partner named
    may_be_new, is_fixed = CHANGES[name](root, language)
    answer = check_json(monkeypatch, capsys, root)
    unexpected = [found for found in not_known(answer) if not may_be_new(found[0], found[2])]
    assert unexpected == []
    # Ruling 6: without the tree-sitter extra no file of a language it measures is fully checked, so no entry of an
    # existing file of it is fixed; the entries of a file that no longer exists are fixed whatever the environment
    fixed = [entry for entry in before if is_fixed(entry)
             and (finds_bodies(language) or not (root / entry["file"]).exists())]
    assert answer["baseline"]["fixed"] == len(fixed)
    # The single-file gates: the API's and the MCP tools' check of each remaining file, and pre-commit
    for stem in BASE:
        if (root / FAMILIES[language].path(stem)).exists():
            listed = tool_findings(root, language, stem)
            assert [found for found in listed if not may_be_new(FAMILIES[language].path(stem), found[1])] == []
    untagged = pre_commit_untagged(monkeypatch, capsys, tmp_path, root)
    assert [line for line in untagged if "renamed_one" not in line and "zeroth_one" not in line
            and "Holder_" not in line] == [] or name == "a copy that sorts first"


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_baseline_records_every_duplicate_body_and_the_cap_hides_no_new_finding(language, tmp_path,
                                                                                    monkeypatch, capsys):
    """Ruling 7: twelve copies in one file, each with its partner in another (the gates list ten): the baseline holds
    twelve entries; with the first copy gone, the eleventh is listed and is known, one entry is fixed, and the two
    the cap hides are never fixed. Mutant: the cap not lifted for the command (the eleventh new); the fixed count not
    lowered by what the cap hides (fixed 2 before any change)"""
    many = [(f"copy_{index:02d}", index) for index in range(12)]
    root = write_project(tmp_path / "p", language, {"many": many,
                                                    "other": [(f"mate_{index:02d}", index) for index in range(12)]})
    take_baseline(monkeypatch, capsys, root)
    held = [entry for entry in entries(root) if entry["type"] == "duplicate_content" and "/many." in entry["file"]]
    assert len(held) == (12 if finds_bodies(language) else 0)
    answer = check_json(monkeypatch, capsys, root)
    assert not_known(answer) == [] and answer["baseline"]["fixed"] == 0  # the two the cap hides are not fixed
    write_file(root, language, "many", many[1:])
    answer = check_json(monkeypatch, capsys, root)
    assert not_known(answer) == []  # the eleventh copy, listed now, is known
    # Fixed: every entry of copy_00, and the body entry of mate_00, whose only partner it was; none where the files
    # are not fully checked (ruling 6: the languages the environment does not measure)
    gone = [entry for entry in entries(root) if "copy_00" in entry["subject"]
            or ("mate_00" in entry["subject"] and entry["type"] == "duplicate_content")]
    assert answer["baseline"]["fixed"] == (len(gone) if finds_bodies(language) else 0)


def test_hidden_bodies_lower_the_fixed_count_by_the_unpaired_bodies_at_most(tmp_path, monkeypatch, capsys):
    """Review L7: a file whose hidden bodies are new (two copies added above the cap, with no entry) and whose long
    function was shortened counts its size entry as fixed: the lowering takes at most the unpaired body entries"""
    many = [(f"copy_{index:02d}", index + 1) for index in range(10)]
    root = write_project(tmp_path / "p", "python", {"many": many, "other": [(f"mate_{index:02d}", index + 1)
                                                                              for index in range(12)]})
    path = root / "src" / "many.py"
    path.write_text(path.read_text(encoding="utf-8") + "\n\ndef long_one():\n"
                    + "".join(f"    x{i} = {i}\n" for i in range(over("python", FUNCTION) - 1)), encoding="utf-8")
    take_baseline(monkeypatch, capsys, root)
    held = [e for e in entries(root) if e["file"] == "src/many.py"]
    assert sum(1 for e in held if e["type"] == "duplicate_content") == 10 and any(e["type"] == "size" for e in held)
    write_file(root, "python", "many", many + [("copy_10", 11), ("copy_11", 12)])  # the two the cap hides, new
    answer = check_json(monkeypatch, capsys, root, "src/many.py")
    assert answer["baseline"]["fixed"] == 1 and answer["baseline"]["new"] == 0  # the size entry; the hidden are unlisted


# ---------- The rows of section 1 of the design, on its trial projects (Python) ----------

BODY = ("    total = 0\n    for item in items:\n        if item is None:\n            continue\n"
        "        if item < 0:\n            total -= item * 2\n        else:\n            total += item * 3\n"
        "        if total > 1000:\n            total = total % 1000\n        elif total < -1000:\n"
        "            total = -(abs(total) % 1000)\n    result = [total, len(items), total * len(items)]\n"
        "    return result\n")


def _t1(tmp_path):
    """Trial t1: three files hold one body"""
    root = tmp_path / "t1"
    for rel, name in (("src/core.py", "compute"), ("src/gen/g.py", "compute_gen"), ("src/x.py", "third")):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(f"def {name}(items):\n{BODY}", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n    severity: warning\n", encoding="utf-8")
    return root


def test_the_rows_of_section_1_a_duplicate_body(tmp_path, monkeypatch, capsys):
    root = _t1(tmp_path)
    take_baseline(monkeypatch, capsys, root)
    assert {e["subject"] for e in entries(root) if e["type"] == "duplicate_content"} == {
        "function 'compute'", "function 'compute_gen'", "function 'third'"}
    baseline = (root / ".headrace" / "baseline.json").read_bytes()
    # src/gen/** put into enforcement.ignore_patterns: known 4, nothing new, nothing fixed
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"ignore_patterns": ["src/gen/**"]}}),
                                                       encoding="utf-8")
    assert counts(check_json(monkeypatch, capsys, root)) == {"known": 4, "new": 0, "worsened": 0, "fixed": 0}
    (root / ".headrace" / "enforcement.json").unlink()
    # a fourth copy in src/a.py, which sorts first: known 6, new 2 (the copy's own two findings)
    (root / "src" / "a.py").write_text(f"def fourth(items):\n{BODY}", encoding="utf-8")
    assert counts(check_json(monkeypatch, capsys, root)) == {"known": 6, "new": 2, "worsened": 0, "fixed": 0}
    (root / "src" / "a.py").unlink()
    # compute renamed to calc in core.py: known 5, new 1, fixed 1 (the renamed function itself)
    (root / "src" / "core.py").write_text(f"def calc(items):\n{BODY}", encoding="utf-8")
    assert counts(check_json(monkeypatch, capsys, root)) == {"known": 5, "new": 1, "worsened": 0, "fixed": 1}
    (root / "src" / "core.py").write_text(f"def compute(items):\n{BODY}", encoding="utf-8")
    assert (root / ".headrace" / "baseline.json").read_bytes() == baseline  # the gates write nothing


def test_the_row_of_section_1_a_moved_file(tmp_path, monkeypatch, capsys):
    """src/core.py renamed to src/kernel.py: nothing new, nothing fixed (rule 2.2, identical content)"""
    root = _t1(tmp_path)
    take_baseline(monkeypatch, capsys, root)
    (root / "src" / "core.py").rename(root / "src" / "kernel.py")
    answer = check_json(monkeypatch, capsys, root)
    assert counts(answer) == {"known": 6, "new": 0, "worsened": 0, "fixed": 0}
    assert answer["baseline"]["moved_from"] == {"src/kernel.py": "src/core.py"}


def test_the_row_of_section_1_twenty_four_copies(tmp_path, monkeypatch, capsys):
    """Trial t5: 24 functions of one body in two files, one function deleted: 1 fixed, nothing new, and the file
    passes (today: new 20, fixed 20, risk 100)"""
    root = tmp_path / "t5"
    (root / "pkg").mkdir(parents=True)
    (root / "pyproject.toml").write_text("[project]\nname = 't5'\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "rules.yaml").write_text("duplication:\n  content:\n    severity: warning\n", encoding="utf-8")
    for stem in ("a", "b"):
        (root / "pkg" / f"{stem}.py").write_text(
            "\n\n".join(f"def {stem}_{i:02d}(items):\n{BODY}" for i in range(12)), encoding="utf-8")
    take_baseline(monkeypatch, capsys, root)
    assert sum(1 for e in entries(root) if e["type"] == "duplicate_content") == 24
    (root / "pkg" / "a.py").write_text(
        "\n\n".join(f"def a_{i:02d}(items):\n{BODY}" for i in range(1, 12)), encoding="utf-8")
    answer = check_json(monkeypatch, capsys, root)
    assert counts(answer) == {"known": 22, "new": 0, "worsened": 0, "fixed": 1} and answer["go_ahead"]
