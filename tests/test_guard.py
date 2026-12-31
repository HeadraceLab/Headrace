"""
Headrace unit tests
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from headrace import Headrace


def test_check_naming(sample_project):
    """Naming checks"""
    guard = Headrace(str(sample_project))
    
    # Bad names
    bad_code = """
def getUserData(userId):
    return userId
"""
    result = guard.check_new_code("test.py", bad_code)
    assert result.risk_score > 0
    assert any(v.type == "naming" for v in result.violations)
    print("✅ naming check test passed")
    
    # Good names
    good_code = """
def get_user_data(user_id):
    return user_id
"""
    result = guard.check_new_code("test.py", good_code)
    assert not any(v.severity == "error" for v in result.violations)
    print("✅ naming convention test passed")


def test_check_size(sample_project):
    """Size checks"""
    guard = Headrace(str(sample_project))
    
    # Large file
    big_code = "\n".join([f"def func_{i}(): pass" for i in range(1200)])  # past Python's range (design A)
    result = guard.check_new_code("test.py", big_code)
    assert any(v.type == "size" for v in result.violations)
    print("✅ size check test passed")


def test_pre_flight_check(sample_project):
    """Pre-commit check"""
    guard = Headrace(str(sample_project))
    
    code = """
def get_user_data(user_id):
    return user_id
"""
    result = guard.check_new_code("test.py", code)
    # Assert the exact verdict (FC-54: the old 'risk_score' in str(result) held for any CheckResult)
    assert result.file == "test.py"
    assert result.go_ahead is True and result.risk_level == "low"
    assert result.risk_score < 30
    assert not [v for v in result.violations if v.severity in ("error", "warning")]
    assert result.summary.startswith("✅")
    
    broken = guard.check_new_code("test.py", "def get_user_data(:\n")
    assert broken.file == "test.py"
    assert broken.go_ahead is False and broken.risk_level == "high"
    assert any(v.type == "parse_error" and v.severity == "error" for v in broken.violations)
    print("✅ pre-commit check test passed")


def test_suggest_refactoring(sample_project):
    """Refactoring recommendations"""
    guard = Headrace(str(sample_project))
    
    suggestions = guard.suggest_refactoring()
    assert isinstance(suggestions, list)
    print("✅ refactoring recommendation test passed")


if __name__ == "__main__":
    test_check_naming()
    test_check_size()
    test_pre_flight_check()
    test_suggest_refactoring()
    print("\n🎉 All tests passed!")
