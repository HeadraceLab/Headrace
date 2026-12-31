"""safe_write through a symbolic link that leads nowhere (the lead's ruling (b) of 2026-12-03 on IT-1): not a
cannot-tell. The designer's text on safe_write reads "a name not yet there; links resolved": a write is judged and
made by its resolved path, and a name not yet there is the ordinary case of a new file. What must hold, each here:
(i) the answer names the path that was written (the resolved one); (ii) the floor and `protect` judge the resolved
path: a link that leads nowhere whose target is a protected name is refused as the direct spelling is; (iii) the
scope, the exemptions and the layer are those of the resolved path, and since K2 line 2 (12-4) those of the name
written as well, a finding under either blocking; (iv) a link that leads nowhere outside the project
is refused as an existing outside target is."""
import os
import sys

import pytest
import yaml

from headrace import safe_write_file

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="symbolic links and modes (POSIX)")

PY = sys.executable
GOOD = "def good_value():\n    return 2\n"
# An error-level finding by a pattern of the rules (forbidden_patterns.custom): the write is blocked where it is checked
HELD_BACK = "def held_value():\n    return blockme()\n"
PATTERN = {"forbidden_patterns": {"custom": [{"id": "no-blockme", "regex": "blockme", "severity": "error"}]}}


def _project(tmp_path, rules=None, files=(), links=()):
    root = tmp_path / "p"
    for rel in ("src/__init__.py",) + tuple(files):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("VALUE = 1\n", encoding="utf-8")
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    if rules is not None:
        (root / ".headrace").mkdir()
        (root / ".headrace" / "rules.yaml").write_text(yaml.safe_dump(rules, sort_keys=False), encoding="utf-8")
    for rel, target in links:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        os.symlink(target, root / rel)
    return root


def _written(root, rel, code=GOOD):
    return safe_write_file(rel, code, str(root))


# ---------- (i) the answer names the resolved path ----------

def test_the_answer_names_the_path_that_was_written(tmp_path):
    root = _project(tmp_path, links=[("src/new.py", "real_new.py")])
    result = _written(root, "src/new.py")
    assert result["action"] == "written", result
    assert "src/real_new.py" in result["message"], result
    assert (root / "src" / "real_new.py").read_text(encoding="utf-8") == GOOD
    assert os.path.islink(root / "src" / "new.py")


# ---------- (ii) the floor and protect judge the resolved path ----------

@pytest.mark.parametrize("rules, target", [
    (None, ".headrace/rules.py"),  # the rules file's directory, absent
    ({"second_opinion": {"name": "reviewer", "command": [PY, "tools/review.py"]}}, "tools/review.py"),  # the floor
    ({"second_opinion": {"name": "reviewer", "command": [PY, "tools/review.py"], "protect": ["secret/**"]}},
     "secret/a.py"),  # a protect entry
], ids=["rules-directory", "floor", "protect"])
def test_a_link_to_a_protected_name_not_yet_there_is_refused_as_its_direct_spelling(tmp_path, rules, target):
    root = _project(tmp_path, rules, links=[("src/alias.py", os.path.relpath(target, "src"))])
    direct, linked = _written(root, target), _written(root, "src/alias.py")
    assert direct["action"] == "rejected", direct
    assert linked["action"] == "rejected", linked
    assert not os.path.lexists(root / target)


# ---------- (iii) the scope, the exemptions and the layer are the resolved path's ----------

LAYERS = {"layers": [{"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
                     {"name": "repositories", "pattern": "src/repositories/**"}]}
IMPORTING = "from src.repositories.store import VALUE\n\n\ndef shown_value():\n    return VALUE\n"


@pytest.mark.parametrize("rules, held, free, code", [
    ({**PATTERN, "exemptions": [{"pattern": "gen/**", "reason": "generated"}]}, "src/x.py", "gen/x.py", HELD_BACK),
    ({**PATTERN, "scope": ["src/**"]}, "src/x.py", "tools/x.py", HELD_BACK),
    ({**LAYERS, "enforcement": {"rules": [{"name": "layers", "threshold": 25, "check_type": "pre-write",
                                           "blocking": True}]}},
     "src/views/x.py", "src/other/x.py", IMPORTING),
], ids=["exemptions", "scope", "layer"])
def test_a_link_is_judged_by_the_place_it_leads_to(tmp_path, rules, held, free, code):
    files = ["src/repositories/__init__.py", "src/repositories/store.py", "src/views/__init__.py",
             "src/other/__init__.py", "gen/__init__.py", "tools/__init__.py"]
    links = [(f"{os.path.dirname(free)}/to_held.py", os.path.relpath(held, os.path.dirname(free))),
             (f"{os.path.dirname(held)}/to_free.py", os.path.relpath(free, os.path.dirname(held)))]
    root = _project(tmp_path, rules, files=files, links=links)
    assert _written(root, held, code)["action"] == "blocked"  # the two places differ when written directly
    assert _written(root, free, code)["action"] == "written"
    os.remove(root / free)
    assert _written(root, f"{os.path.dirname(free)}/to_held.py", code)["action"] == "blocked"
    assert not os.path.lexists(root / held)
    # K2 line 2, 12-4 (the lead's ruling of 2026-12-19): a write through a link is judged under the name written as
    # well; the link stands in the held place, so the write is blocked there, and the free place is not written
    assert _written(root, f"{os.path.dirname(held)}/to_free.py", code)["action"] == "blocked"
    assert not os.path.lexists(root / free)


# ---------- (iv) a link that leads nowhere outside the project ----------

def test_a_link_that_leads_nowhere_outside_is_refused_as_an_existing_outside_target(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "there.py").write_text("VALUE = 2\n", encoding="utf-8")
    root = _project(tmp_path, links=[("src/gone.py", str(outside / "gone.py")),
                                     ("src/there.py", str(outside / "there.py"))])
    existing, nowhere = _written(root, "src/there.py"), _written(root, "src/gone.py")
    assert existing["action"] == nowhere["action"] == "rejected", (existing, nowhere)
    assert nowhere["message"].replace("gone", "there") == existing["message"]
    assert sorted(os.listdir(outside)) == ["there.py"]
    assert (outside / "there.py").read_text(encoding="utf-8") == "VALUE = 2\n"
