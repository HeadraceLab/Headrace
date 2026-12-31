"""Tests for benchmark module"""
from headrace.benchmark import Benchmark, BenchmarkSuite, BenchmarkResult


class TestBenchmark:
    def test_init(self):
        b = Benchmark()
        assert b.warmup_iterations == 3
        assert b.benchmark_iterations == 10

    def test_run(self):
        b = Benchmark(benchmark_iterations=3)
        result = b.run("test", lambda: 42)
        assert result.name == "test"
        assert result.iterations == 3
        assert result.avg_time >= 0
        assert result.ops_per_second >= 0

    def test_run_suite(self):
        b = Benchmark(benchmark_iterations=2)
        tests = [
            {"name": "test1", "func": lambda: 1},
            {"name": "test2", "func": lambda: 2},
        ]
        suite = b.run_suite("MySuite", tests)
        assert suite.name == "MySuite"
        assert len(suite.results) == 2


class TestBenchmarkResult:
    def test_creation(self):
        r = BenchmarkResult(
            name="test", iterations=10, total_time=1.0,
            avg_time=0.1, min_time=0.05, max_time=0.15,
            std_dev=0.02, ops_per_second=10.0
        )
        assert r.name == "test"
        assert r.iterations == 10


class TestBenchmarkSuite:
    def test_summary(self):
        suite = BenchmarkSuite(name="Test Suite")
        suite.results = [
            BenchmarkResult(
                name="test1", iterations=5, total_time=0.5,
                avg_time=0.1, min_time=0.08, max_time=0.12,
                std_dev=0.01, ops_per_second=10.0
            )
        ]
        summary = suite.summary()
        assert "Test Suite" in summary
        assert "test1" in summary
