"""
Tests for Headrace v0.2 features
- JavaScript/TypeScript support
- Circular dependency visualization
- Performance benchmarking
"""

import pytest

from headrace import (
    Headrace,
    DependencyVisualizer,
    CycleDetector,
    Benchmark,
)



class TestJSsupport:
    """JavaScript/TypeScript support tests"""
    
    def test_naming_checker_js(self):
        """Tests the JavaScript naming check"""
        from headrace.checker import NamingChecker
        
        checker = NamingChecker({}, language="javascript")
        
        # Correct camelCase naming
        code = "function getUserData() { return {}; }"
        violations = checker.check(code, "test.js")
        assert len(violations) == 0
        
        # Incorrect snake_case naming
        code = "function get_user_data() { return {}; }"
        violations = checker.check(code, "test.js")
        assert len(violations) > 0
        assert any("get_user_data" in v.message for v in violations)
    
    def test_naming_checker_ts(self):
        """Tests the TypeScript naming check"""
        from headrace.checker import NamingChecker
        
        checker = NamingChecker({}, language="typescript")
        
        # Correct PascalCase class name
        code = "class UserData { name: string; }"
        violations = checker.check(code, "test.ts")
        assert len(violations) == 0
        
        # Incorrect snake_case class name
        code = "class user_data { name: string; }"
        violations = checker.check(code, "test.ts")
        assert len(violations) > 0
    
    def test_dependency_checker_js(self):
        """Tests the JavaScript dependency check"""
        from headrace.checker import DependencyChecker
        
        layers = [
            {"name": "views", "pattern": "src/views/**", "forbidden_dependencies": ["repositories"]},
            {"name": "services", "pattern": "src/services/**", "forbidden_dependencies": ["views"]},
            {"name": "repositories", "pattern": "src/repositories/**", "forbidden_dependencies": []},
        ]
        
        checker = DependencyChecker(layers, language="javascript")
        
        # An allowed dependency
        code = "import { UserService } from '../services/user';"
        violations = checker.check("src/views/UserView.js", code, {})
        assert len(violations) == 0
        
        # A forbidden dependency
        code = "import { UserRepository } from '../repositories/user';"
        violations = checker.check("src/views/UserView.js", code, {})
        assert len(violations) > 0
        assert any("is forbidden" in v.message for v in violations)
    
    def test_duplication_checker_js(self):
        """Tests the JavaScript duplication check"""
        from headrace.checker import DuplicationChecker
        
        checker = DuplicationChecker(language="javascript")
        
        # A duplicate function name
        code = "function getUser() { return {}; }"
        project_map = {"functions": {"getUser": {"file": "existing.js"}}}
        violations = checker.check(code, project_map)
        assert len(violations) > 0
        assert any("getUser" in v.message for v in violations)
    
    def test_guard_detect_language(self, sample_project):
        """Tests automatic language detection"""
        guard = Headrace(str(sample_project))
        assert guard.language == "python"
    
    def test_guard_explicit_language(self, sample_project):
        """Tests an explicit language setting"""
        guard = Headrace(str(sample_project), language="javascript")
        assert guard.language == "javascript"


class TestVisualization:
    """Circular dependency visualization tests"""
    
    def test_dependency_visualizer(self):
        """Tests the dependency visualizer"""
        visualizer = DependencyVisualizer()
        
        visualizer.add_node("A", layer="views")
        visualizer.add_node("B", layer="services")
        visualizer.add_edge("A", "B")
        
        mermaid = visualizer.generate_mermaid()
        assert "graph TD" in mermaid
        assert "A" in mermaid
        assert "B" in mermaid
    
    def test_cycle_visualization(self):
        """Tests circular dependency visualization"""
        visualizer = DependencyVisualizer()
        
        # Create a cycle
        visualizer.add_node("A", layer="views")
        visualizer.add_node("B", layer="services")
        visualizer.add_edge("A", "B", is_circular=True)
        visualizer.add_edge("B", "A", is_circular=True)
        
        mermaid = visualizer.generate_mermaid(highlight_cycles=True)
        assert "circular" in mermaid.lower()
    
    def test_cycle_detector(self):
        """Tests the cycle detector"""
        detector = CycleDetector()
        
        # Create a cycle: A -> B -> C -> A
        detector.add_edge("A", "B")
        detector.add_edge("B", "C")
        detector.add_edge("C", "A")
        
        cycles = detector.detect_cycles()
        assert len(cycles) > 0
        assert any("A" in cycle and "B" in cycle and "C" in cycle for cycle in cycles)
    
    def test_no_cycles(self):
        """Tests a dependency graph without cycles"""
        detector = CycleDetector()
        
        # A dependency graph without cycles
        detector.add_edge("A", "B")
        detector.add_edge("B", "C")
        
        cycles = detector.detect_cycles()
        assert len(cycles) == 0
    
    def test_guard_visualize(self, sample_project):
        """Tests the Guard visualization methods"""
        guard = Headrace(str(sample_project))
        
        mermaid = guard.visualize_dependencies()
        assert "graph TD" in mermaid
        
        mermaid = guard.visualize_cycles()
        assert "graph TD" in mermaid
    
    def test_dependency_report(self, sample_project):
        """Tests the dependency report"""
        guard = Headrace(str(sample_project))
        
        report = guard.get_dependency_report()
        assert "total_files" in report
        assert "total_imports" in report
        assert "total_cycles" in report
        assert "visualization" in report
        assert "cycle_visualization" in report


class TestBenchmark:
    """Performance benchmark tests"""
    
    def test_benchmark(self):
        """Tests a benchmark run"""
        benchmark = Benchmark(benchmark_iterations=3, warmup_iterations=1)
        
        def dummy_func():
            return sum(range(100))
        
        result = benchmark.run("dummy", dummy_func)
        
        assert result.name == "dummy"
        assert result.iterations == 3
        assert result.avg_time > 0
        assert result.ops_per_second > 0
    
    def test_benchmark_suite(self):
        """Tests the benchmark suite"""
        benchmark = Benchmark(benchmark_iterations=3, warmup_iterations=1)
        
        def func_a():
            return sum(range(100))
        
        def func_b():
            return sum(range(200))
        
        suite = benchmark.run_suite("Test Suite", [
            {"name": "func_a", "func": func_a},
            {"name": "func_b", "func": func_b},
        ])
        
        assert suite.name == "Test Suite"
        assert len(suite.results) == 2
    
    def test_benchmark_summary(self):
        """Tests the benchmark summary"""
        benchmark = Benchmark(benchmark_iterations=3, warmup_iterations=1)
        
        def dummy_func():
            return sum(range(100))
        
        suite = benchmark.run_suite("Test Suite", [
            {"name": "dummy", "func": dummy_func},
        ])
        
        summary = suite.summary()
        assert "Test Suite" in summary
        assert "dummy" in summary
    
    def test_guard_benchmark(self, sample_project):
        """Tests the Guard benchmark"""
        guard = Headrace(str(sample_project))
        
        suite = guard.benchmark(iterations=2)
        
        assert suite.name == "Headrace"
        assert len(suite.results) > 0


class TestIntegration:
    """Integration tests"""
    
    def test_js_code_check(self, sample_project):
        """Tests checking JavaScript code"""
        guard = Headrace(str(sample_project), language="javascript")
        
        code = """
function getUserData(userId) {
    return fetch(`/api/users/${userId}`);
}
"""
        result = guard.check_new_code("src/api.js", code)
        assert result is not None
        assert result.risk_score >= 0
    
    def test_ts_code_check(self, sample_project):
        """Tests checking TypeScript code"""
        guard = Headrace(str(sample_project), language="typescript")
        
        code = """
interface User {
    id: number;
    name: string;
}

function getUser(id: number): User {
    return { id, name: "test" };
}
"""
        result = guard.check_new_code("src/user.ts", code)
        assert result is not None
        assert result.risk_score >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
