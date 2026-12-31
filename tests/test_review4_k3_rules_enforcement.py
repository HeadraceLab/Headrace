"""Round 4, K3: the enforcement layer and write helpers, with tests added item by item from the test-quality audit (FC).

FC-29 rule threshold boundary (exactly reaching the threshold triggers); FC-30 default post-write threshold 80; FC-31 path-component comparison ignores zero-width and other format characters;
FC-33 a raising callback does not affect the result; FC-4 the cache write root treats .headrace case-insensitively; FC-34 an explicit cache directory outside the project;
FC-35 safe_write_text targeting the project root, and a project given through a link alias.
"""
import json
import os
import sys
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.enforcement import EnforcementLayer
from headrace.utils import CACHE_GITIGNORE, cache_write_root, ensure_cache_dir, safe_write_text

needs_symlink = pytest.mark.skipif(sys.platform == "win32", reason="requires symbolic links")


def _code(warnings, infos=0):
    """A __main__.py with `warnings` naming warnings (10 points each) and `infos` constant-naming infos (5 points each); no test file needed"""
    body = "".join(f"def BadName{i}():\n    pass\n\n\n" for i in range(warnings))
    body += "".join(f"lower_{i} = {i}\n" for i in range(infos))
    return body


def _layer(root, rules=None):
    if rules is not None:
        (root / ".headrace").mkdir(exist_ok=True)
        (root / ".headrace" / "enforcement.json").write_text(json.dumps({"enforcement": {"rules": rules}}),
                                                               encoding="utf-8")
    return EnforcementLayer(str(root))


def _score(root, code):
    return Headrace(str(root), language="python").check_new_code("pkg/__main__.py", code).risk_score


# ---------- FC-29: exactly reaching the threshold triggers ----------

def test_custom_blocking_rule_triggers_at_threshold(tmp_path):
    layer = _layer(tmp_path, [{"name": "strict_gate", "description": "strict", "check_type": "pre-write",
                               "threshold": 40, "blocking": True}])
    blocked = []
    layer.register_callback("on_block", blocked.append)
    assert _score(tmp_path, _code(4)) == 40
    result = layer.check_before_write("pkg/__main__.py", _code(4))
    assert not result.passed and result.action_taken == "blocked"
    assert blocked and blocked[-1]["rule"] == "strict_gate"
    assert _score(tmp_path, _code(3, 1)) == 35
    assert layer.check_before_write("pkg/__main__.py", _code(3, 1)).action_taken == "passed"


def test_custom_warning_rule_triggers_at_threshold(tmp_path):
    layer = _layer(tmp_path, [{"name": "soft_gate", "description": "reminder", "check_type": "pre-write",
                               "threshold": 30, "blocking": False}])
    assert layer.check_before_write("pkg/__main__.py", _code(3)).action_taken == "warned"
    assert layer.check_before_write("pkg/__main__.py", _code(2, 1)).action_taken == "passed"


@pytest.mark.parametrize("warnings,infos,warned", [(8, 0, True), (7, 1, False), (8, 1, True), (9, 0, True)])
def test_post_write_warning_threshold_is_80(tmp_path, warnings, infos, warned):
    """FC-29 / FC-30: the default post_write_verify threshold is 80, so exactly 80 points warns of the threshold; the write
    completes as usual. Below it, 75 points do not pass the pass threshold 60, which the recheck states (AZL-28)"""
    layer = _layer(tmp_path)
    code = _code(warnings, infos)
    result = layer.safe_write("pkg/__main__.py", code, force=True)
    assert result["action"] == "written"
    assert result["risk_score"] == warnings * 10 + infos * 5
    assert result["post_check"].startswith("post-write recheck warning: risk " if warned
                                           else "post-write recheck warning: the check does not pass: "), result


def test_default_post_write_rule_threshold():
    rule = next(r for r in EnforcementLayer.DEFAULT_RULES if r.check_type == "post-write")
    assert rule.threshold == 80 and rule.blocking is False


# ---------- FC-31: zero-width characters cannot get around the git directory-name comparison ----------

@pytest.mark.parametrize("name", ["gi​t~1", "git‍~1", "﻿git~1", "GIT~1", "git~1."])
def test_git_short_name_with_format_characters_is_rejected(tmp_path, name):
    result = _layer(tmp_path).safe_write(f"{name}/hooks/pre-commit.py", "x = 1\n", force=True)
    assert result["action"] == "rejected", result
    assert not (tmp_path / name).exists()


def test_plain_directory_still_writable(tmp_path):
    assert _layer(tmp_path).safe_write("gitx/hooks.py", "x = 1\n", force=True)["action"] == "written"


# ---------- FC-33: a raising callback does not affect the write result ----------

def test_failing_callbacks_do_not_change_results(tmp_path):
    layer = _layer(tmp_path)

    def boom(data):
        raise ZeroDivisionError("callback failed")

    for event in ("before_write", "after_write", "on_block", "on_warn"):
        layer.register_callback(event, boom)
    written = layer.safe_write("pkg/mod.py", "def ok():\n    return 1\n")
    assert written["success"] is True and written["action"] == "written"
    assert (tmp_path / "pkg" / "mod.py").exists()
    blocked = layer.safe_write("pkg/bad.py", "def broken(:\n")
    assert blocked["action"] == "blocked"
    rejected = layer.safe_write(".hidden/x.py", "x = 1\n")
    assert rejected["action"] == "rejected"
    warned = layer.safe_write("pkg/__main__.py", _code(8), force=True)
    assert warned["action"] == "written" and warned["post_check"].startswith("post-write recheck warning")
    assert layer.check_before_write("pkg/x.py", "def broken(:\n").action_taken == "blocked"


# ---------- FC-4: case variants of .headrace ----------

@pytest.mark.parametrize("variant", [".headrace", ".HEADRACE", ".Headrace"])
def test_cache_under_any_case_of_guard_dir_uses_project_root(tmp_path, variant):
    assert cache_write_root(tmp_path, tmp_path / variant / "cache") == Path(os.path.abspath(tmp_path))


def test_other_cache_dirs_are_their_own_root(tmp_path):
    other = tmp_path / "build-cache" / "lag"
    assert cache_write_root(tmp_path, other) == Path(os.path.abspath(other))


def _case_insensitive(directory: Path) -> bool:
    probe = directory / "CaseProbe"
    probe.mkdir()
    try:
        return (directory / "caseprobe").exists()
    finally:
        probe.rmdir()


@needs_symlink
def test_case_variant_cache_dir_cannot_escape_through_link(tmp_path):
    from headrace.incremental import IncrementalScanner
    project = tmp_path / "project"
    project.mkdir()
    if not _case_insensitive(project):
        pytest.skip("the file system is case-sensitive: .HEADRACE and .headrace are two directories")
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(str(outside), str(project / ".headrace"), target_is_directory=True)
    (project / "app.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    scanner = IncrementalScanner(project, cache_dir=project / ".HEADRACE" / "cache", gitignore=None)
    scanner.update_cache("app.py", {"functions": ["run"]})
    assert list(outside.iterdir()) == []


# ---------- FC-34: an explicitly given cache directory outside the project ----------

def test_explicit_cache_dir_outside_root_is_created(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "elsewhere" / "deep" / "cache"
    directory = ensure_cache_dir(outside, root=project)
    assert directory == outside.resolve()
    assert (outside / ".gitignore").read_text(encoding="utf-8") == CACHE_GITIGNORE


# ---------- FC-35: two edge cases of safe_write_text ----------

@pytest.mark.parametrize("target", [None, ".", ""])
def test_writing_the_project_root_is_a_directory_error(tmp_path, target):
    with pytest.raises(IsADirectoryError):
        safe_write_text(tmp_path, tmp_path if target is None else target, "x")


def test_project_root_error_is_an_oserror_for_callers(tmp_path):
    """Callers catch OSError (safe_write returns failed instead of raising IndexError)"""
    with pytest.raises(OSError):
        safe_write_text(tmp_path, str(tmp_path), "x")


@needs_symlink
def test_realpath_target_under_linked_root_is_accepted(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    os.symlink(str(real), str(alias), target_is_directory=True)
    written = safe_write_text(alias, real.resolve() / "x.py", "hi")
    assert written.name == "x.py"
    assert (real / "x.py").read_text(encoding="utf-8") == "hi"
