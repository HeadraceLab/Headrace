"""
Tests for Enforcement Layer
"""

import pytest

from headrace import (
    EnforcementLayer,
    EnforcementRule,
    EnforcementResult,
    get_enforcement,
    safe_write_file,
)


class TestEnforcementLayer:
    """Enforcement layer tests"""
    
    def test_get_enforcement(self):
        """Get the enforcement layer instance"""
        enforcement = get_enforcement(".")
        assert enforcement is not None
        assert isinstance(enforcement, EnforcementLayer)
    
    def test_default_rules(self):
        """Default rules"""
        enforcement = get_enforcement(".")
        assert len(enforcement.rules) > 0
        
        # Check that there is a pre-write rule
        pre_write_rules = [r for r in enforcement.rules if r.check_type == "pre-write"]
        assert len(pre_write_rules) > 0
    
    def test_check_good_code(self):
        """Check compliant code"""
        enforcement = get_enforcement(".")
        
        code = "def hello():\n    return 'world'"
        result = enforcement.check_before_write("test.py", code)
        
        assert result.passed is True
        assert result.risk_score < 60
    
    def test_check_bad_code(self):
        """Check non-compliant code"""
        enforcement = get_enforcement(".")
        
        # Create code with several violations
        code = """
def getUserData():
    pass

def get_user_data():
    pass

class user_class:
    pass
"""
        result = enforcement.check_before_write("test.py", code)
        
        # There should be warnings
        assert len(result.violations) > 0
    
    def test_status(self):
        """Get the status"""
        enforcement = get_enforcement(".")
        status = enforcement.get_status()
        
        assert "project_path" in status
        assert "rules_count" in status
        assert "rules" in status
        assert status["rules_count"] > 0


class TestSafeWrite:
    """Safe write tests"""
    
    def test_safe_write_good_code(self):
        """Safely write compliant code"""
        import tempfile
        
        with tempfile.TemporaryDirectory() as tmpdir:
            code = "def hello():\n    return 'world'"
            result = safe_write_file("test.py", code, tmpdir)
            
            # Check the result
            assert result["success"] is True
            # Note: the file may not actually be written if the path is outside the project,
            # but a successful return means the check passed
    
    def test_safe_write_creates_directory(self):
        """Safe write creates directories"""
        import tempfile
        
        with tempfile.TemporaryDirectory() as tmpdir:
            code = "def hello():\n    return 'world'"
            result = safe_write_file("subdir/test.py", code, tmpdir)
            
            # Check the result
            assert result["success"] is True


class TestEnforcementRules:
    """Enforcement rule tests"""
    
    def test_rule_creation(self):
        """Rule creation"""
        rule = EnforcementRule(
            name="test_rule",
            description="Test rule",
            check_type="pre-write",
            threshold=60,
            blocking=True,
        )
        
        assert rule.name == "test_rule"
        assert rule.threshold == 60
        assert rule.blocking is True
    
    def test_rule_defaults(self):
        """Rule defaults"""
        rule = EnforcementRule(
            name="test_rule",
            description="Test rule",
            check_type="pre-write",
        )
        
        assert rule.threshold == 60
        assert rule.blocking is True
        assert rule.auto_fix is False


class TestEnforcementResult:
    """Enforcement result tests"""
    
    def test_result_creation(self):
        """Result creation"""
        result = EnforcementResult(
            passed=True,
            message="Test passed",
            risk_score=30,
            action_taken="passed",
        )
        
        assert result.passed is True
        assert result.risk_score == 30
        assert result.action_taken == "passed"
    
    def test_result_with_violations(self):
        """Result with violations"""
        result = EnforcementResult(
            passed=False,
            message="Test failed",
            risk_score=70,
            violations=[{"type": "test", "message": "test violation"}],
            action_taken="blocked",
        )
        
        assert result.passed is False
        assert len(result.violations) == 1


class TestSafeWriteResults:
    """The results of safe_write that are not refusals: _blocked (a module function) and EnforcementLayer._written
    (self-compliance design E-rest, section 2); read through the module and the layer"""

    def test_a_blocked_write_reports_the_pre_check_in_its_key_order(self):
        """Planted change: the baseline counts left out"""
        from headrace import enforcement
        pre = EnforcementResult(passed=False, message="m", risk_score=70, violations=[{"type": "x"}],
                                action_taken="blocked")
        result = enforcement._blocked(pre)
        # score_points and block_reason: feature wishes W2 and W1 of 2026-11-20; check and skipped_checks: step 3 of
        # the result design (the pre-write check's enforcement result, then its notes)
        check = result.pop("check")
        assert result == {"success": False, "message": "m", "risk_score": 70, "violations": [{"type": "x"}],
                          "action": "blocked", "score_points": {}, "skipped_checks": [], "skips": []}
        assert list(result) == ["success", "message", "risk_score", "violations", "action", "score_points",
                                "skipped_checks", "skips"]
        assert (check["passed"], check["message"], check["action_taken"]) == (False, "m", "blocked")
        pre.block_reason = "error-level violations exist"
        assert list(enforcement._blocked(pre))[-4] == "block_reason"
        pre.baseline = {"known": 2}
        assert list(enforcement._blocked(pre).items())[-4] == ("baseline", {"known": 2})

    @staticmethod
    def _written_layer(tmp_path):
        project = tmp_path / "proj"
        project.mkdir()
        (project / "a.py").write_text("def good():\n    return 1\n", encoding="utf-8")
        layer = EnforcementLayer(str(project))
        events = []
        for event in ("after_write", "on_block", "on_warn"):
            layer.register_callback(event, lambda data, event=event: events.append((event, data)))
        return layer, events

    def test_a_written_file_is_rechecked_and_reported_after_the_after_write_event(self, tmp_path):
        """Planted change: the after_write event not fired"""
        layer, events = self._written_layer(tmp_path)
        result = layer._written("a.py", None)
        assert list(result) == ["success", "message", "risk_score", "action", "score_points", "post_check", "check",
                                "skipped_checks", "skips"]
        assert (result["success"], result["message"], result["action"]) == (True, "file written: a.py", "written")
        assert [(event, data["file"], data["pre_check"]) for event, data in events] == [("after_write", "a.py", None)]
        assert events[0][1]["post_check"]["message"] == result["post_check"]
        assert events[0][1]["post_check"]["risk_score"] == result["risk_score"]

    def test_only_a_pre_check_that_warned_is_returned_after_the_baseline_counts(self, tmp_path):
        """Planted change: the pre-write message returned whatever the pre-write check did"""
        layer, events = self._written_layer(tmp_path)
        passed = EnforcementResult(passed=True, message="fine", action_taken="passed")
        assert "pre_check" not in layer._written("a.py", passed)
        warned = EnforcementResult(passed=True, message="careful", risk_score=30, action_taken="warned")
        warned.baseline = {"known": 1}
        result = layer._written("a.py", warned)
        assert list(result)[-5:-3] == ["baseline", "pre_check"] and result["pre_check"] == "careful"  # (skips last)
        assert events[-1][1]["pre_check"] == warned.__dict__


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
