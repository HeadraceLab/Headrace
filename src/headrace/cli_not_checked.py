"""
CLI not checked - the closing line of a pre-commit check that passes (ruling RV4), with the counts and the verdict
words of the files no check ran for, which moved to core_not_checked with the directory result (stream dir-move of
2026-11-29) and are re-exported here.
"""
from headrace.utils import count_noun
from headrace.core_not_checked import (NOTHING_CHECKED, NOT_CHECKED_COUNT, NO_CHECKS_KIND,  # noqa: F401  (re-exported)
                                     SKIPPED_DIRECTORY_KIND, OUTSIDE_SCOPE_KIND, _kinds, _field, is_not_checked,
                                     not_checked_kind, not_checked_reason, not_checked_counts, not_checked_line,
                                     checked_files_pass, no_file_checked, nothing_checked, common_reason, listed_name,
                                     not_checked_marked, refusal_reason)


def pre_commit_passed(checked: int, files: int, word: str = "staged") -> str:
    """The closing line of a pre-commit check that passes (ruling RV4): of files staged (word "staged") or changed
    ("changed") files, checked were checked: "⏭️ no staged file was checked (3 staged files)" when none was, "✅ check
    passed: 1 file checked, 2 files not checked" when some were not, "✅ check passed" when every one was"""
    if not checked:
        return f"⏭️ no {word} file was checked ({count_noun(files, word + ' file', plural=word + ' files')})"
    if checked < files:
        return f"✅ check passed: {count_noun(checked, 'file')} checked, {count_noun(files - checked, 'file')} not checked"
    return "✅ check passed"
