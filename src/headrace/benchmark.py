"""
Benchmark - performance benchmarks

Measures the time taken and the peak memory of scans and checks.
"""

import time
import tracemalloc
import statistics
from typing import Dict, List, Callable, Any
from dataclasses import dataclass, field
from pathlib import Path

from .repository_files import FILE_KINDS, as_text_mode, read_repository_file
from .safe_io import NotRegularFile, path_exists


# Upper limit on iterations per benchmark (the same for the CLI option and the MCP tool)
MAX_ITERATIONS = 100


@dataclass
class BenchmarkResult:
    """Result of a single benchmark (times in seconds, memory in bytes)."""
    name: str
    iterations: int
    total_time: float
    avg_time: float
    min_time: float
    max_time: float
    std_dev: float
    ops_per_second: float
    memory_peak: int = 0
    memory_avg: int = 0
    details: Dict[str, Any] = field(default_factory=dict)
    
    def stat_lines(self) -> List[str]:
        """Readable lines describing each statistic (shared by the Markdown summary and the CLI output)."""
        lines = [
            f"Iterations: {self.iterations}",
            f"Average time: {self.avg_time * 1000:.2f} ms",
            f"Min time: {self.min_time * 1000:.2f} ms",
            f"Max time: {self.max_time * 1000:.2f} ms",
            f"Std dev: {self.std_dev * 1000:.2f} ms",
            f"Ops per second: {self.ops_per_second:.0f}",
        ]
        if self.memory_peak:
            lines.append(f"Peak memory: {self.memory_peak / 1024 / 1024:.2f} MB")
        return lines


@dataclass
class BenchmarkSuite:
    """A benchmark suite."""
    name: str
    results: List[BenchmarkResult] = field(default_factory=list)
    timestamp: float = 0
    
    def summary(self) -> str:
        """Generate a Markdown summary."""
        lines = [f"# Benchmark results: {self.name}\n"]
        
        for result in self.results:
            lines.append(f"## {result.name}")
            lines.extend(f"- {line}" for line in result.stat_lines())
            lines.append("")
        
        return "\n".join(lines)


class Benchmark:
    """Runs performance benchmarks."""
    
    def __init__(self, warmup_iterations: int = 3, 
                 benchmark_iterations: int = 10):
        self.warmup_iterations = warmup_iterations
        self.benchmark_iterations = benchmark_iterations
    
    def run(self, name: str, func: Callable, *args, **kwargs) -> BenchmarkResult:
        """Run a benchmark.
        
        Args:
            name: benchmark name
            func: the function to benchmark
            *args, **kwargs: arguments for the function
            
        Returns:
            BenchmarkResult
        
        Raises:
            ValueError: benchmark_iterations is less than 1
        
        Leaves the tracemalloc state unchanged: if it was not tracing on entry, tracing is on only while
        measuring (and is stopped even if the benchmarked function raises); if the host is already
        tracing, it is neither started nor stopped, and the memory peak is offset by the amount already
        allocated on entry (an approximation).
        """
        if not isinstance(self.benchmark_iterations, int) or self.benchmark_iterations < 1:
            raise ValueError(f"benchmark_iterations must be an integer of at least 1: {self.benchmark_iterations!r}")
        
        # Warm up
        for _ in range(self.warmup_iterations):
            func(*args, **kwargs)
        
        # Start memory tracing
        started_here = not tracemalloc.is_tracing()
        if started_here:
            tracemalloc.start()
        baseline = 0 if started_here else tracemalloc.get_traced_memory()[0]
        try:
            # Run the benchmark
            times = []
            for _ in range(self.benchmark_iterations):
                start = time.perf_counter()
                func(*args, **kwargs)
                end = time.perf_counter()
                times.append(end - start)
            
            # Read memory usage
            current, peak = tracemalloc.get_traced_memory()
        finally:
            if started_here:
                tracemalloc.stop()
        current, peak = max(0, current - baseline), max(0, peak - baseline)
        
        # The statistics and the result
        return self._result(name, times, current, peak)

    def _result(self, name: str, times: List[float], current: int, peak: int) -> BenchmarkResult:
        """run's result: the timing statistics of the measured iterations and the memory figures"""
        avg_time = statistics.mean(times)
        min_time = min(times)
        max_time = max(times)
        std_dev = statistics.stdev(times) if len(times) > 1 else 0
        ops_per_second = 1.0 / avg_time if avg_time > 0 else 0
        
        return BenchmarkResult(
            name=name,
            iterations=self.benchmark_iterations,
            total_time=sum(times),
            avg_time=avg_time,
            min_time=min_time,
            max_time=max_time,
            std_dev=std_dev,
            ops_per_second=ops_per_second,
            memory_peak=peak,
            memory_avg=current,
        )
    
    def run_suite(self, suite_name: str, 
                  tests: List[Dict[str, Any]]) -> BenchmarkSuite:
        """Run a benchmark suite.
        
        Args:
            suite_name: suite name
            tests: list of benchmarks, each with name, func, args, kwargs
            
        Returns:
            BenchmarkSuite
        """
        suite = BenchmarkSuite(name=suite_name, timestamp=time.time())
        
        for test in tests:
            result = self.run(
                test["name"],
                test["func"],
                *test.get("args", ()),
                **test.get("kwargs", {})
            )
            suite.results.append(result)
        
        return suite
    
    def compare(self, suite1: BenchmarkSuite, 
                suite2: BenchmarkSuite) -> str:
        """Compare two sets of benchmark results (as a Markdown table); changes are computed relative
        to suite1 as the baseline.
        
        Args:
            suite1: the baseline suite
            suite2: the suite to compare against it
            
        Returns:
            the comparison as a string
        """
        lines = [f"# Performance comparison: {suite1.name} (baseline) vs {suite2.name} (comparison)\n"]
        
        # Match results by name
        results1 = {r.name: r for r in suite1.results}
        results2 = {r.name: r for r in suite2.results}
        
        common_tests = set(results1.keys()) & set(results2.keys())
        
        if not common_tests:
            return "No common tests to compare"
        
        lines.append("| Test | Baseline average (ms) | Comparison average (ms) | Change |")
        lines.append("|------|-----------|-----------|------|")
        
        for test_name in sorted(common_tests):
            r1 = results1[test_name]
            r2 = results2[test_name]
            
            time1 = r1.avg_time * 1000
            time2 = r2.avg_time * 1000
            
            if time1 > 0:
                change = ((time2 - time1) / time1) * 100
                change_str = f"{change:+.1f}%"
            else:
                change_str = "n/a"
            
            lines.append(f"| {test_name} | {time1:.2f} | {time2:.2f} | {change_str} |")
        
        return "\n".join(lines)


def benchmark_guard(guard, test_files: List[Path], 
                    iterations: int = 5) -> BenchmarkSuite:
    """Benchmark Headrace: the speed of its own checks. A second opinion of the project is not asked meanwhile: the
    benchmark is no check, and starts no program the rules name"""
    from .core_second_opinion import not_asked
    benchmark = Benchmark(benchmark_iterations=iterations)
    test_codes = _load_test_codes(test_files)
    tests = _build_guard_tests(guard, test_codes)
    with not_asked(guard):
        return benchmark.run_suite("Headrace", tests)


def _load_test_codes(test_files: List[Path]) -> List[tuple]:
    """Load the contents of the files to benchmark with: a named file that does not exist is passed over, and when none
    is named or none exists, the built-in sample code is used. A named file that exists and is no regular file (a
    directory, a socket, a named pipe, a device) raises NotRegularFile, a ValueError, whose message begins with the
    file as named; one that cannot be read raises the OSError of its open (the one reader of repository files)"""
    codes = []
    for file_path in test_files:
        if path_exists(file_path):
            read = read_repository_file(None, file_path, FILE_KINDS["named_input"])
            if read.refusal is not None and isinstance(read.refusal.error, NotRegularFile):
                raise NotRegularFile(f"{file_path}: {read.refusal.error}") from None
            codes.append((str(file_path), as_text_mode(read.raise_for_refusal(), "utf-8", "ignore")))
    if not codes:
        codes = [("test.py", "def hello():\n    print('hello')"), ("test.js", "function hello() {\n    console.log('hello');\n}")]
    return codes


def _build_guard_tests(guard, test_codes: List[tuple]) -> List[dict]:
    """Build the list of benchmarks for the guard."""
    tests = [
        {"name": "scan_project", "func": guard.scan_project},
        {"name": "check_new_code", "func": guard.check_new_code, "args": (test_codes[0][0], test_codes[0][1])},
        {"name": "suggest_refactoring", "func": guard.suggest_refactoring},
    ]
    if len(test_codes) > 1:
        tests.append({"name": "check_new_code_js", "func": guard.check_new_code, "args": (test_codes[1][0], test_codes[1][1])})
    return tests


def benchmark_checker(checker, test_codes: List[str], 
                      name: str = "Checker",
                      iterations: int = 10) -> BenchmarkSuite:
    """Benchmark a single checker.
    
    Args:
        checker: checker instance
        test_codes: list of code samples to benchmark with
        name: suite name
        iterations: number of iterations
        
    Returns:
        BenchmarkSuite
    """
    benchmark = Benchmark(benchmark_iterations=iterations)
    
    tests = []
    for i, code in enumerate(test_codes):
        tests.append({
            "name": f"check_code_{i}",
            "func": checker.check,
            "args": (code,),
        })
    
    return benchmark.run_suite(name, tests)
