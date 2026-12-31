"""
Headrace - a lightweight code architecture checker

Checks code architecture without relying on Git history, which suits small and new projects.
"""

from . import derived as _derived  # noqa: F401  (first: the token of the program is made before its modules are loaded)
from ._version import __version__

from .guard import Headrace
from .core import Violation, CheckResult
from .config import ConfigManager
from .scanning import ProjectScanning
from .scanner import ProjectScanner
from .checker import (
    NamingChecker,
    DependencyChecker,
    DuplicationChecker,
    SizeChecker,
    TestCoverageChecker,
)
from .visualization import DependencyVisualizer, CycleDetector
from .benchmark import Benchmark, BenchmarkSuite, benchmark_guard
from .graph_json import (
    GraphJsonReader,
    GraphJsonVisualizer,
    create_visualization_from_graph_json,
)
from .sync import DataSync, SyncManager, SyncResult
from .enforcement import EnforcementLayer, EnforcementRule, EnforcementResult, get_enforcement, safe_write_file
from .utils import write_log, to_dict, get_logger

__all__ = [
    "__version__",
    "Headrace",
    "Violation",
    "CheckResult",
    "ConfigManager",
    "ProjectScanning",
    "ProjectScanner",
    "NamingChecker",
    "DependencyChecker",
    "DuplicationChecker",
    "SizeChecker",
    "TestCoverageChecker",
    "DependencyVisualizer",
    "CycleDetector",
    "Benchmark",
    "BenchmarkSuite",
    "benchmark_guard",
    "GraphJsonReader",
    "GraphJsonVisualizer",
    "create_visualization_from_graph_json",
    "DataSync",
    "SyncManager",
    "SyncResult",
    "EnforcementLayer",
    "EnforcementRule",
    "EnforcementResult",
    "get_enforcement",
    "safe_write_file",
    "write_log",
    "to_dict",
    "get_logger",
]
