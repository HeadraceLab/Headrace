"""The pin table of tests/test_self_check.py: every finding of `headrace check . --no-baseline` on the repository, per
file, without its line number. One finding per line, sorted, so that changes which remove findings delete lines and
merge without conflicts. The table may only shrink.

FINDINGS holds (file, type, severity, message). The notes of the test-file check are not pinned: the check, which
goes by file name, is off for the repository's own code (the one entry of `exemptions` in .headrace/rules.yaml, with its
reason), and tests/test_self_modules_reached.py asks whether the suite reaches each module of the package."""

FINDINGS = [
]
