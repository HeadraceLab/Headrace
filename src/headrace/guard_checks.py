"""
Guard checks - the checks of the Headrace class: the checks of a file, of new code and of bytes, the path and scope
predicates they share, the result builder and the violation callback (docs/API.md, "Checks")

The methods are those of Headrace (guard.py), which lists _HeadraceChecks among its bases; they are moved here unchanged,
and every attribute they read is set in Headrace.__init__.
"""

from typing import List, Optional, Callable, Tuple

from .config_not_read import add_not_read_notes
from .core import Violation, CheckResult
from .core_road import road  # one call of the API: operation, the opinion's budget (Q4), the notes
from .result_notes import Cut


def left_out_said(guard, file_path: str) -> Optional[Tuple[str, str]]:
    """(skipped_checks note, summary) of a file the checks of guard (a Headrace) leave out whole, as left_out_mark
    gives it, for an answer about that file being made: when a FILE switched off the directory that leaves it out, the
    answer names that file and that directory too (its reason is handed to the call in hand; design K5, line L1, the
    lead's ruling (a) of 2026-12-20). check_dependency asks it for its source; None for a guard without a checker"""
    core = getattr(guard, "_checker", None)
    return core._said_left_out(file_path) if hasattr(core, "_said_left_out") else None


def judge_files_of_a_change(guard) -> None:
    """From here on every file that guard (a Headrace) is given to check is one of a change, so that a whole merge conflict in its
    code is a finding (CoreChecker._conflicts_of_a_change): said by check --base, before it checks the first file of its
    selection. A guard with tracked_paths (pre-commit) starts so"""
    guard._checker.files_of_a_change = True


class _HeadraceChecks:
    """The checks of Headrace (docs/API.md, "Checks"): a mixin of guard.Headrace"""

    def normalize_path(self, file_path) -> Tuple[Optional[str], Optional[Violation]]:
        """Entry path normalization (contract C1): returns (project-relative POSIX path, None) or (None, path-error
        violation) without raising"""
        return self._checker.normalize_path(file_path)

    def make_result(self, file_path: str, violations: List[Violation],
                    skipped_checks: Optional[List[str]] = None, match_baseline: bool = True) -> CheckResult:
        """Build a check result from a list of violations under contract C4 (go_ahead, risk score, risk level, and
        summary agree); skipped_checks is carried over; the violations are matched against the baseline in effect
        unless match_baseline is false (then their marks are kept)"""
        return self._checker.make_result(file_path, violations, skipped_checks,
                                         match_baseline=match_baseline)

    def skipped_checks(self, file_path: str, code: str) -> List[str]:
        """The skipped_checks of a check of code written to file_path: the check is made, and what it says of itself is the
        list (CoreChecker.listed_result). The one difference: no program of a second opinion is started for it, so where a
        check would start one the list says that whether it answers is not known. The violation callback is not called"""
        return self._skipped_checks_and_skips(file_path, code)[0]

    def _skipped_checks_and_skips(self, file_path: str, code: str) -> Tuple[List[str], List[Cut]]:
        """skipped_checks(file_path, code) and the records of the cuts among them, of one check, as its result has them. One
        call of the API (core_road): the scan and the check read files of the repository, and what their readers refuse is
        named here as in the result of a check"""
        with road():
            result = self._checker.listed_result(file_path, code, self.project_map)
        return list(result.skipped_checks), list(result.skips)

    @property
    def not_read_notes(self) -> Tuple[str, ...]:
        """The notes of the rules' settings the loader did not read as written (config_not_read) and of the files of
        the project not used (result_notes), each once: inside a call, what that call's readers and the kept things it
        used refused; outside one, the notes kept with what the guard holds (CoreChecker.not_read_notes)"""
        return tuple(self._checker.not_read_notes)

    def is_gitignored(self, file_path: str) -> bool:
        """Whether the repository's .gitignore files ignore the file (a project-relative path), as the scan reads
        them: such a file is not scanned and its checks list "file ignored by .gitignore"; always False with the
        switch off"""
        return self._checker.is_gitignored(file_path)

    def in_scope(self, file_path: str) -> bool:
        """Whether the file (project-relative path) is inside the scope of the rules file; always True without a scope"""
        return self._checker.in_scope(file_path)

    def left_out(self, file_path: str) -> bool:
        """Whether the checks leave the file (project-relative path) out, as check_file does: outside the scope of the
        rules file, ignored by .gitignore, exempt, or matched by the enforcement ignore_patterns"""
        return self._checker._not_checked(file_path) is not None or self._checker._should_ignore(file_path)

    def check_new_code(self, file_path: str, code: str) -> CheckResult:
        with road():
            result = self._checker.check_new_code(file_path, code, self.project_map)
        for violation in result.violations:
            self._notify_violation(violation)
        return result

    def check_file(self, file_path: str, incremental: bool = False) -> CheckResult:
        with road():
            return self._checker.check_file(file_path, self.project_map)

    def check_bytes(self, file_path: str, data: bytes) -> CheckResult:
        """Check by byte content (e.g. the version in the Git staging area): the verdict matches check_file reading the same
        bytes; file_path is a project-relative path used literally (see CoreChecker.check_bytes)"""
        with road():
            return self._checker.check_bytes(file_path, data, self.project_map)

    def check_naming(self, code: str, file_path: str = "") -> List[Violation]:
        """Check naming: the language is chosen by the extension of file_path (the project language when no path is
        given). An empty list for a path no check covers (no language the project checks, or generated code) is
        explained by naming_skips(code, file_path)"""
        return self._checker.check_naming(code, file_path)

    def naming_skips(self, code: str, file_path: str = "") -> List[str]:
        """The skipped_checks notes of check_naming(code, file_path): why the names were not checked (none when they
        were), then the notes of the rules' settings not read, as every answer they can change ends with them"""
        notes = list(self._checker.naming_skips(code, file_path))
        add_not_read_notes(notes, self.not_read_notes)
        return notes

    def set_violation_callback(self, callback: Callable[[Violation], None]):
        self._on_violation_callback = callback

    def _notify_violation(self, violation: Violation):
        if self._on_violation_callback:
            try:
                self._on_violation_callback(violation)
            except Exception:
                pass

    # Backward-compatible aliases
    def check_file_incremental(self, file_path: str, force: bool = False) -> CheckResult:
        return self.check_file(file_path)

    def auto_check(self, file_path: str, code: str) -> CheckResult:
        return self.check_new_code(file_path, code)
