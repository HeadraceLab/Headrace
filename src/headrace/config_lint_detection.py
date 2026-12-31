"""headrace rules check on scan.detect_by_files (the designer's answer 31 of 2026-11-27; design-nesting-and-detection-20261128.md
section 2, "What the outputs show", with the lead's ruling H1): one info per language the key added, one for a primary
taken from the project's own files (the fallback's line of reply 8, item 7, worded for the key on), one for a reach
taken from them for a primary with no file, and a warning
when the project names its languages, which leaves the key without effect (the lead's ruling F2). Nothing with the
key off."""
from headrace.config_reach import reach_by_files
from headrace.languages import language_family
from headrace.utils import count_noun

# One info per language the key added
BY_ITS_OWN_FILES = ("{language} is a project language by its own files ({files}, no marker; scan.detect_by_files): its "
                    "files are checked; name the project languages in language to fix the set")
# The info of a primary no marker decides, taken from its files (with the key off: config_lint_families.FALLBACK_LINE)
PRIMARY_BY_FILES = ("no language marker: the primary language is {language}, by its own files ({files}; "
                    "scan.detect_by_files); shared naming reaches its files; name the language in language to fix it")
# The info of a primary with no source file whose reach the files give (the lead's ruling H1)
REACH_BY_FILES = ("the primary language {primary} has no source file: shared naming reaches {language}, by its own files "
                  "({files}; scan.detect_by_files); name the language in language to fix it")
# The warning of the key beside named languages (rules check reads the language key of the rules file)
NO_EFFECT = "scan.detect_by_files has no effect: the project languages are named (language key of {source})"
# The basis of the primary family in rules check --families when the key took it from the files
OWN_FILES_BASIS = "the project's own files"


def lint_detection(scanning, manager, add, rules_file) -> None:
    """rules check's lines on scan.detect_by_files (see the module docstring); the warning lies in the rules file
    (rules_file, as rules check shows it), the infos in no single file"""
    if getattr(scanning, "language_marks", None) is None:  # the key off
        return
    if scanning.explicit:
        add("warning", NO_EFFECT.format(source=manager.rules_source), rules_file)
        return
    detected = scanning.detected
    evidence = detected.evidence or {}
    for language in detected.by_files:
        files = count_noun(evidence.get(language_family(language), 0), "file")
        add("info", BY_ITS_OWN_FILES.format(language=language, files=files), None)
    primary_files = evidence.get(language_family(detected.primary), 0)
    if detected.primary_by_files and primary_files:
        add("info", PRIMARY_BY_FILES.format(language=detected.primary, files=count_noun(primary_files, "file")), None)
    reach = reach_by_files(scanning)
    if reach is not None:
        files = count_noun(evidence.get(language_family(reach), 0), "file")
        add("info", REACH_BY_FILES.format(primary=scanning.language, language=reach, files=files), None)


def primary_from_files(scanning) -> bool:
    """Whether scan.detect_by_files took the primary, or the reach of a primary with no file, from the project's own
    files (the basis OWN_FILES_BASIS)"""
    detected = getattr(scanning, "detected", None)
    return bool(getattr(detected, "primary_by_files", False)) or reach_by_files(scanning) is not None
