"""safe_write and the family files (step D2 of rules per language; design 0.3, section 6 and test 9; the designer's
answers C1 and C4): with an explicit shared file elsewhere, that file and every rules.*.yaml in its directory are
protected, a known family or not, existing or not, with the refusal of the rules file, so that an agent cannot write a
sibling that is read later. By the verification of C4 this matters where a project allows .yaml through
safe_write.allow_extensions and keeps its shared file inside the project and outside .headrace/: that case is built and
tested here. The default place is unchanged."""
import json

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer

REFUSAL = "refusing to write to the rules file this tool is using: {} (can only be changed by hand)"


def _project(root):
    (root / "src").mkdir(parents=True)
    (root / "pyproject.toml").write_text("", encoding="utf-8")
    (root / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "team.yaml").write_text("size:\n  max_file_lines: 300\n", encoding="utf-8")
    (root / "config" / "rules.go.yaml").write_text("size:\n  max_file_lines: 90\n", encoding="utf-8")
    (root / ".headrace").mkdir()
    (root / ".headrace" / "enforcement.json").write_text(json.dumps({"safe_write": {"allow_extensions": [".yaml"]}}),
                                                       encoding="utf-8")
    return root


def _layer(root, config="config/team.yaml"):
    return EnforcementLayer(str(root), guard=Headrace(str(root), str(root / config) if config else None))


@pytest.mark.parametrize("name", ["rules.go.yaml", "rules.js.yaml", "rules.java.yaml", "rules.old.yaml",
                                  "rules.a.b.yaml", "rules.go.bak.yaml", "RULES.Rust.YAML", "team.yaml"])
def test_every_rules_yaml_beside_an_explicit_shared_file_is_refused(tmp_path, name):
    root = _project(tmp_path)
    before = sorted(path.name for path in (root / "config").iterdir())
    result = _layer(root).safe_write(f"config/{name}", "size:\n  max_file_lines: 1\n")
    assert result["success"] is False and result["error"] == REFUSAL.format(f"config/{name}")
    assert sorted(path.name for path in (root / "config").iterdir()) == before


def test_the_refusal_also_holds_for_a_path_written_another_way(tmp_path):
    root = _project(tmp_path)
    result = _layer(root).safe_write("src/../config/rules.cpp.yaml", "a: 1\n")
    assert result["success"] is False and "rules file this tool is using" in result["error"]
    assert not (root / "config" / "rules.cpp.yaml").exists()


def test_other_yaml_files_are_written_as_before(tmp_path):
    root = _project(tmp_path)
    layer = _layer(root)
    for path in ("config/other.yaml", "config/rulesx.go.yaml", "src/rules.go.yaml"):
        result = layer.safe_write(path, "a: 1\n")
        assert result["success"] is True, (path, result)


def test_without_an_explicit_shared_file_nothing_new_is_protected_and_the_default_place_is_as_before(tmp_path):
    root = _project(tmp_path)
    layer = _layer(root, config=None)
    assert layer.safe_write("config/rules.go.yaml", "a: 1\n")["success"] is True
    result = layer.safe_write(".headrace/rules.go.yaml", "a: 1\n")
    assert result["success"] is False and result["error"].startswith("refusing to write to a hidden path")


def test_the_directory_is_also_compared_by_identity_so_another_spelling_of_its_path_is_refused(tmp_path):
    """The review of D2, remark b on T-54: the same directory reached through a spelling of its path that the
    comparison by names does not know (a bind mount, a firmlink, an alias the forms do not resolve) is refused as the
    directory itself is: the target's parent is compared by file identity. The spelling is given as the form here,
    since on this file system every alias also resolves to a name the comparison by names knows"""
    import os
    from pathlib import Path
    root = _project(tmp_path)
    layer = _layer(root)
    root_abs, root_real = Path(os.path.abspath(root)), root.resolve()
    target = root_real / "config" / "rules.go.yaml"
    assert layer._family_sibling(root_abs, root_real, target, [("elsewhere", "rules.go.yaml")]) is True
    other = root_real / "src" / "rules.go.yaml"
    assert layer._family_sibling(root_abs, root_real, other, [("elsewhere", "rules.go.yaml")]) is False
