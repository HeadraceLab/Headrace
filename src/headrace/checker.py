"""
Checkers - the collection of checkers

Each checker is a separate module in the checkers/ package; this module re-exports them so they can be imported from
one place.
"""

from .checkers.base import Violation
from .checkers.naming import NamingChecker
from .checkers.dependency import DependencyChecker
from .checkers.duplication import DuplicationChecker
from .checkers.size import SizeChecker
from .checkers.coverage import TestCoverageChecker

__all__ = ["Violation", "NamingChecker", "DependencyChecker", "DuplicationChecker", "SizeChecker", "TestCoverageChecker"]
