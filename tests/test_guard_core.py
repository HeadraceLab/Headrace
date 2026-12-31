"""
Tests for Headrace Core Module
"""

import pytest
import os
from pathlib import Path

from headrace import Headrace
from headrace.core import Violation, CheckResult


class TestHeadrace:
    """Headrace core tests"""
    
    def test_init(self):
        """Initialization"""
        guard = Headrace(".")
        # the project made absolute against the current directory, links not resolved (C06-2, K2 line 2)
        assert guard.project_path == Path(os.path.abspath("."))
        assert guard.language in ("python", "javascript", "typescript")
    
    def test_check_new_code(self):
        """Check new code"""
        guard = Headrace(".")
        
        code = "def hello():\n    return 'world'"
        result = guard.check_new_code("test.py", code)
        
        assert isinstance(result, CheckResult)
        assert result.file == "test.py"
        assert result.risk_score >= 0
        assert result.risk_score <= 100
    
    def test_check_file(self):
        """Check a file"""
        guard = Headrace(".")
        
        result = guard.check_file("src/headrace/utils.py")
        assert isinstance(result, CheckResult)
        assert result.file == "src/headrace/utils.py"
    
    def test_check_file_not_exists(self):
        """Check a file that does not exist"""
        guard = Headrace(".")
        
        result = guard.check_file("nonexistent.py")
        assert result.risk_score == 100
        assert not result.go_ahead
    
    def test_scan_project(self, sample_project):
        """Scan the project"""
        guard = Headrace(str(sample_project))
        
        project_map = guard.scan_project()
        assert "files" in project_map
        assert "functions" in project_map
        assert "imports" in project_map
        assert len(project_map["files"]) > 0
    
    def test_suggest_refactoring(self):
        """Refactoring suggestions"""
        guard = Headrace(".")
        
        suggestions = guard.suggest_refactoring()
        assert isinstance(suggestions, list)
    
    def test_visualize_dependencies(self, sample_project):
        """Dependency visualization"""
        guard = Headrace(str(sample_project))
        
        mermaid = guard.visualize_dependencies()
        assert "graph TD" in mermaid
        assert "subgraph" in mermaid
    
    def test_visualize_cycles(self):
        """Circular dependency visualization"""
        guard = Headrace(".")
        
        mermaid = guard.visualize_cycles()
        assert "graph TD" in mermaid
    
    def test_benchmark(self):
        """Performance benchmark"""
        guard = Headrace(".")
        
        suite = guard.benchmark(iterations=2)
        assert suite.name == "Headrace"
        assert len(suite.results) > 0
    
    def test_get_dependency_report(self):
        """Dependency report"""
        guard = Headrace(".")
        
        report = guard.get_dependency_report()
        assert "total_files" in report
        assert "total_cycles" in report
        assert "visualization" in report


class TestViolation:
    """Violation data class tests"""
    
    def test_creation(self):
        """Creation"""
        v = Violation(
            type="naming",
            severity="warning",
            message="Test message",
        )
        assert v.type == "naming"
        assert v.severity == "warning"
        assert v.message == "Test message"
    
    def test_defaults(self):
        """Defaults"""
        v = Violation(
            type="test",
            severity="info",
            message="test",
        )
        assert v.line == 0
        assert v.file == ""
        assert v.suggestion == ""


class TestCheckResult:
    """CheckResult data class tests"""
    
    def test_creation(self):
        """Creation"""
        result = CheckResult(
            file="test.py",
            violations=[],
            risk_score=50,
            go_ahead=True,
            summary="Test summary",
        )
        assert result.file == "test.py"
        assert result.risk_score == 50
        assert result.go_ahead is True
    
    def test_defaults(self):
        """Defaults"""
        result = CheckResult(file="test.py")
        assert result.violations == []
        assert result.risk_score == 0
        assert result.go_ahead is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
