"""Ruling P1e (row F7): a Qt class imported under an alias (`from PyQt5.QtWidgets import QWidget as Base`) is matched
by naming.override_bases as it is unaliased: the last segment of the module path the import gives the base is a
candidate too. The module aliases (`from PyQt5 import QtWidgets as W`, `import PyQt5.QtWidgets as qw`) were matched
already (by the written last segment, QWidget).

Mutant: the last segment of the resolved path left out (the aliased class is reported again).
"""
import pytest

from headrace.checkers.naming import NamingChecker

# The fact-finder's qt_alias/pkg/widgets.py, with the brief's three import forms
WIDGETS = """from PyQt5.QtWidgets import QWidget as Base
from PyQt5 import QtWidgets as W
import PyQt5.QtWidgets as qw
from PyQt5.QtWidgets import QWidget


class Aliased(Base):
    def paintEvent(self, event):
        pass


class FromModuleAlias(W.QWidget):
    def paintEvent(self, event):
        pass


class ImportAlias(qw.QWidget):
    def paintEvent(self, event):
        pass


class Plain(QWidget):
    def paintEvent(self, event):
        pass


class NotQt(object):
    def paintEvent(self, event):
        pass
"""


def _names(code, bases):
    checker = NamingChecker({"override_bases": bases}, "python")
    return sorted((v.line, v.message.split("'")[1]) for v in checker.check(code, "pkg/widgets.py")
                  if v.message.startswith("function name"))


def test_an_aliased_qt_class_is_matched_by_its_own_name():
    assert _names(WIDGETS, ["Q[A-Z]*"]) == [(28, "paintEvent")]


def test_without_the_key_every_method_is_checked():
    assert [name for _, name in _names(WIDGETS, [])] == ["paintEvent"] * 5


@pytest.mark.parametrize("code", [
    "from app.base import Thing as Base\n\n\nclass A(Base):\n    def paintEvent(self, event):\n        pass\n",
], ids=["non-qt-alias"])
def test_an_alias_of_a_class_the_pattern_does_not_match_stays_checked(code):
    assert [name for _, name in _names(code, ["Q[A-Z]*"])] == ["paintEvent"]


def test_a_pattern_naming_a_package_matches_no_class_imported_from_it():
    """The review's mutant: every segment of the resolved path a candidate, so `twisted` would match every class
    imported from it"""
    code = ("from twisted.internet.protocol import Factory as Base\n\n\nclass A(Base):\n"
            "    def buildProtocol(self, addr):\n        pass\n")
    assert [name for _, name in _names(code, ["twisted", "internet"])] == ["buildProtocol"]
    assert _names(code, ["Factory"]) == []
