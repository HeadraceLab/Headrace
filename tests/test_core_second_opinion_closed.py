"""What the second opinion closes to the agent's writes (headrace.core_second_opinion_closed; the designer's answer Q5
of 2026-11-30 and the lead's rulings on its review): a thing the project names is closed by every name that reaches
it (invariant 1). Each spelling of a name (a link, .., an absolute path, the project directory in another case, a
Unicode form, a trailing separator), in the argument list (the floor) and in second_opinion.protect, closes the same
thing, and a write by either name of it is refused. A name that leaves the project closes nothing and rules check says
so. second_opinion.protected lists paths and globs that close something, never a name that is no path.

No provider runs here: safe_write judges the location before any check."""
import os
import sys
import unicodedata

import pytest
import yaml

from conformance.entry_calls import tool
from headrace import safe_write_file
from headrace.config_lint import lint_rules

PY = sys.executable
GOOD = "def good_value():\n    return 2\n"


def _project(tmp_path, section, name="p"):
    if sys.platform == "win32":
        pytest.skip("symbolic links: the suite has not yet been run on Windows (docs/TESTING.md)")
    root = tmp_path / name
    (root / "tools").mkdir(parents=True)
    (root / "tools" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    os.symlink("tools", root / "t2")
    (root / "src").mkdir()
    (root / ".headrace").mkdir()
    rules = {"second_opinion": {"name": "reviewer", **section}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    return root


def _spellings(tmp_path):
    """Each spelling of the project's directory tools, as a function of the project root (None: this volume does
    not reach it so)"""
    def other_case(root):
        spelled = root.parent / root.name.upper() / "tools"
        return str(spelled) if os.path.exists(spelled) else None
    return {"plain": lambda root: "tools", "link": lambda root: "t2", "dotdot": lambda root: "src/../tools",
            "from above": lambda root: f"../{root.name}/tools", "absolute": lambda root: str(root / "tools"),
            "root in another case": other_case, "trailing separator": lambda root: "tools/",
            "another case": lambda root: "TOOLS" if os.path.exists(root / "TOOLS") else None}


WRITES = ("tools/x.py", "t2/x.py", "TOOLS/x.py", "tools/review.py", "t2/deep/y.py")


@pytest.mark.parametrize("spelling", sorted(_spellings(None)))
@pytest.mark.parametrize("where", ["floor", "protect"])
def test_every_spelling_of_a_name_closes_it_by_every_name(tmp_path, spelling, where):
    root = _project(tmp_path, {"command": [PY]})
    spelled = _spellings(tmp_path)[spelling](root)
    if spelled is None:
        pytest.skip("this volume does not reach the spelling")
    if where == "protect" and os.path.isabs(spelled):
        pytest.skip("a leading / of a glob is the project root, as in files and scope (the second look's L2)")
    section = {"command": [PY, "-I", spelled]} if where == "floor" else \
        {"command": [PY, "-m", "tools.review"], "protect": [spelled.rstrip("/") + "/**"]}
    rules = {"second_opinion": {"name": "reviewer", **section}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel in WRITES:
        if rel == "TOOLS/x.py" and not os.path.exists(root / "TOOLS"):
            continue
        answer = safe_write_file(rel, GOOD, str(root))
        assert answer["action"] == "rejected", (spelling, where, rel, answer)
    assert (root / "tools" / "review.py").read_text(encoding="utf-8") == "VALUE = 1\n"


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_a_unicode_form_of_a_name_closes_it(tmp_path, form):
    root = _project(tmp_path, {"command": [PY]})
    (root / unicodedata.normalize("NFC", "café")).mkdir()
    spelled = unicodedata.normalize(form, "café")
    if not os.path.exists(root / spelled):
        pytest.skip("this volume tells the two forms apart")
    rules = {"second_opinion": {"name": "reviewer", "command": [PY, "-m", "x"], "protect": [f"{spelled}/**"]}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    for other in ("NFC", "NFD"):
        rel = unicodedata.normalize(other, "café") + "/x.py"
        assert safe_write_file(rel, GOOD, str(root))["action"] == "rejected", (form, other)


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links: not yet run on Windows")
def test_a_glob_that_names_a_file_link_closes_the_link_and_its_target(tmp_path):
    root = _project(tmp_path, {"command": [PY]})
    (root / "impl").mkdir()
    (root / "impl" / "review.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "bin").mkdir()
    os.symlink("../impl/review.py", root / "bin" / "review.py")
    rules = {"second_opinion": {"name": "reviewer", "command": [PY, "-m", "x"], "protect": ["bin/review.py"]}}
    (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    for rel in ("bin/review.py", "impl/review.py"):
        assert safe_write_file(rel, GOOD, str(root))["action"] == "rejected", rel


@pytest.mark.parametrize("glob", ["../elsewhere/**", "tools/../../elsewhere/**"])
def test_a_glob_that_leaves_the_project_closes_nothing_and_rules_check_says_so(tmp_path, glob):
    (tmp_path / "elsewhere").mkdir()
    root = _project(tmp_path, {"command": [PY, "-m", "tools.review"], "protect": [glob, "tools/**"]})
    lines = [item for item in lint_rules(root) if "leads out of the project" in item["message"]]
    assert [item["level"] for item in lines] == ["warning"] and glob in lines[0]["message"], lines
    status = tool(root, "enforcement_status", {})["second_opinion"]["protected"]
    assert glob not in status and "tools/**" in status, status


# ---------- the floor reads the value of an option after its first = (the lead's change of D1) ----------

def test_the_value_after_the_first_equals_sign_is_named(tmp_path):
    root = _project(tmp_path, {"command": [PY, "--script=tools/review.py", "--level=high"]})
    assert safe_write_file("tools/review.py", GOOD, str(root))["action"] == "rejected"
    assert tool(root, "enforcement_status", {})["second_opinion"]["protected"] == ["tools/review.py"]


# ---------- the command names the project directory itself: the whole project is closed ----------

@pytest.mark.parametrize("element", [".", "./", "src/..", "ABSOLUTE"])
def test_a_command_that_names_the_project_directory_closes_the_whole_project(tmp_path, element):
    root = tmp_path / "p"
    root = _project(tmp_path, {"command": [PY, str(root) if element == "ABSOLUTE" else element]})
    for rel in ("src/a.py", "__main__.py", "tools/x.py"):
        answer = safe_write_file(rel, GOOD, str(root))
        assert answer["action"] == "rejected" and "names the whole project" in answer["message"], answer
    lines = [item["level"] for item in lint_rules(root) if "the project directory itself" in item["message"]]
    assert lines == ["info"], lint_rules(root)  # one info line, so that nobody is surprised (the designer's reply 12)


# ---------- what second_opinion.protected lists (L4) ----------

def test_protected_lists_paths_and_closing_globs_never_a_name_that_is_no_path(tmp_path):
    root = _project(tmp_path, {"command": [PY, "-c", "import review", "-m", "tools.review", "t2/review.py"],
                               "protect": ["lib/**", "!lib/docs/**"]})
    # the exclusion is listed as the closing reads it (round 6 L2: an unlisted exclusion said more was closed)
    assert tool(root, "enforcement_status", {})["second_opinion"]["protected"] == ["!lib/docs/**", "lib/**",
                                                                                  "tools/review.py"]
