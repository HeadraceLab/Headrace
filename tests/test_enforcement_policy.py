"""The write policy of the enforcement layer (enforcement_policy.py): _write_target decides where a write may go (the
path phase of safe_write: confinement to the project, a path that denotes a directory, the allowlist write policy)
and gives the refusal, _rejected, as a value instead of returning from safe_write (self-compliance design E-rest,
section 2). The names are read through the module and the layer, so each test fails on its own."""
import pytest

from headrace import enforcement, enforcement_policy

HIDDEN = ("refusing to write to a hidden path: .headrace/rules.yaml (files or directories whose names start with ., "
          "such as .git, .headrace, .github, and .husky, can only be changed by hand)")


def _layer(tmp_path):
    (tmp_path / "proj").mkdir()
    layer = enforcement.EnforcementLayer(str(tmp_path / "proj"))
    events = []
    for event in ("before_write", "after_write", "on_block", "on_warn"):
        layer.register_callback(event, lambda data, event=event: events.append((event, data)))
    return layer, events


def test_the_path_phase_and_the_refusal_live_in_the_policy_mixin():
    for name in ("_write_target", "_rejected"):
        assert name in vars(enforcement_policy._EnforcementPolicy)
        assert name not in vars(enforcement.EnforcementLayer)


def test_an_allowed_path_gives_no_refusal_the_resolved_root_and_the_relative_posix_path(tmp_path):
    """Planted change: the path returned as the caller gave it"""
    layer, events = _layer(tmp_path)
    assert layer._write_target("sub/../pkg/a.py") == (None, (tmp_path / "proj").resolve(), "pkg/a.py")
    assert events == [] and list((tmp_path / "proj").iterdir()) == []


@pytest.mark.parametrize("path, rule, shown, message", [
    ("../x.py", "path_confinement", "../x.py", "path is outside the project directory: ../x.py"),
    ("../x.py/", "path_confinement", "../x.py/", "path is outside the project directory: ../x.py/"),
    (None, "path_confinement", "None", "path is empty"),
    ("x.py/", "directory_path", "x.py", "path ends in /, which denotes a directory, not a file: x.py"),
    ("sub/.", "directory_path", "sub", "path ends in /., which denotes a directory, not a file: sub"),
    (".headrace/rules.yaml", "hidden_path", ".headrace/rules.yaml", HIDDEN),
])
def test_a_refused_path_gives_the_refusal_and_no_target_and_fires_on_block_once(tmp_path, path, rule, shown, message):
    """Planted change: the directory form judged before the confinement"""
    layer, events = _layer(tmp_path)
    refusal, root, target = layer._write_target(path)
    assert (root, target) == (None, None)
    assert refusal == {"success": False, "error": message, "message": message, "risk_score": 100, "violations": [],
                       "action": "rejected", "skipped_checks": [],  # skipped_checks: step 3 of the result design
                       "skips": []}  # and its records of cuts (design K3)
    assert events == [("on_block", {"file": shown, "rule": rule})]


def test_a_file_type_the_policy_does_not_allow_is_refused_with_its_rule(tmp_path):
    """Planted change: the write policy not consulted"""
    layer, events = _layer(tmp_path)
    refusal, root, target = layer._write_target("a.exe")
    assert (refusal["action"], root, target) == ("rejected", None, None)
    assert refusal["error"].startswith("only code files can be written: a.exe is not a code file")
    assert events == [("on_block", {"file": "a.exe", "rule": "file_type"})]


def test_rejected_fires_on_block_before_it_returns_the_refusal_in_its_key_order(tmp_path):
    """Planted change: on_block not fired"""
    layer, events = _layer(tmp_path)
    result = layer._rejected("f.py", "no", "rule_x")
    assert list(result) == ["success", "error", "message", "risk_score", "violations", "action", "skipped_checks",
                            "skips"]
    assert events == [("on_block", {"file": "f.py", "rule": "rule_x"})]


def test_a_refused_file_type_names_the_normalised_project_relative_path(tmp_path):
    """Planted change: the path as the caller gave it reported in the refusal and the on_block event"""
    layer, events = _layer(tmp_path)
    refusal, root, target = layer._write_target("sub/../a.exe")
    assert (refusal["action"], root, target) == ("rejected", None, None)
    assert refusal["error"].startswith("only code files can be written: a.exe is not a code file")
    assert "sub/../a.exe" not in refusal["error"] and "sub/../a.exe" not in refusal["message"]
    assert events == [("on_block", {"file": "a.exe", "rule": "file_type"})]
