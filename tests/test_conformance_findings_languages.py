"""The languages of each kind of finding (headrace.core_findings: Kind.runs_as, Kind.languages, Kind.section, LANGUAGES;
review of S2, finding F1), held against the table of languages and against runs in every language, in the environment
at hand (both run in the full suites):

- a kind's checks (runs_as) are the checks of the table of languages whose findings are of the kind
  (conformance.languages.CHECKS; an r section check is its own kind), and its section's families in the table of keys
  are its languages;
- in the sample of each language (conformance.language_samples, a file that earns every check), every finding is of a
  kind made for the language, and every kind made for it shows: a finding of the kind, or the note the table of
  languages states for this environment;
- in the finding projects, every finding's kind is made for its file's language;
- a missing file and a path outside the project give `file` and `path` in every language, a file that does not parse
  gives `parse_error` in Python alone."""
import re
from pathlib import Path

import pytest

from conformance import languages as listed
from conformance.entry_calls import inside, quiet
from conformance.finding_runs import run_all
from conformance.language_samples import RULES, SAMPLES
from headrace import Headrace, tree_sitter_parser
from headrace.config_keys import row
from headrace.core_findings import BY_NAME, KINDS, NAMES, languages, made_for, settings
from headrace.language_checks import R_SECTION_CHECKS
from headrace.languages import EXTENSION_MAP, LANGUAGE_NAMES

HAS_TREE_SITTER = tree_sitter_parser.get_tree_sitter_parser().is_available()


def test_a_kind_s_checks_are_those_of_the_table_of_languages_that_make_it():
    for kind in KINDS:
        made_by = {check.name for check in listed.CHECKS if check.violation == kind.name}
        made_by |= {kind.name} & set(R_SECTION_CHECKS)
        assert set(kind.runs_as) == made_by, kind.name


def _document_section(key: str) -> str:
    """The key the table of keys names as the document section of a key (or of its mapping): `size` of size.severity"""
    try:
        doc = row(key).doc
    except KeyError:
        doc = row(key.rsplit(".", 1)[0]).doc
    return re.search(r"\(`([^`]+)`\)", doc).group(1)


def test_a_kind_s_section_holds_for_its_languages_and_its_settings():
    """The section's families are the kind's languages, and the section is the one the table of keys documents the
    kind's first setting under (its switch, else its first level key); a kind without settings is named by the
    section's document title"""
    for kind in KINDS:
        if kind.section is not None:
            assert set(row(kind.section).families) == set(languages(kind.name)), kind.name
            first = settings(kind.name)[:1]
            if first:
                assert _document_section(first[0]) == kind.section, kind.name
            else:
                assert kind.readme_check in row(kind.section).doc, kind.name
        else:
            assert not kind.runs_as and not settings(kind.name), kind.name


def _write(root: Path, files: dict) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def sample_results(tmp_path_factory):
    results = {}
    for language, sample in SAMPLES.items():
        root = _write(tmp_path_factory.mktemp(language), sample["files"])
        _write(root, {".headrace/rules.yaml": RULES.format(language=language, views=sample["views"],
                                                          repositories=sample["repositories"])})
        results[language] = Headrace(str(root)).check_file(sample["subject"])
    return results


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_every_finding_of_a_sample_is_of_a_kind_made_for_its_language(language, sample_results):
    assert [v.type for v in sample_results[language].violations if not made_for(v.type, language)] == []


@pytest.mark.parametrize("name,language", [(kind.name, language) for kind in KINDS for language in LANGUAGE_NAMES
                                           if made_for(kind.name, language) and kind.runs_as
                                           and kind.name not in R_SECTION_CHECKS])
def test_every_kind_made_for_a_language_shows_in_its_sample(name, language, sample_results):
    result = sample_results[language]
    shown = []
    for check in (c for c in listed.CHECKS if c.name in BY_NAME[name].runs_as):
        expected = listed.expected(language, check.name, HAS_TREE_SITTER)
        if expected == "finding":
            shown.append(any(v.type == name and check.found(v) for v in result.violations))
        elif expected == "note":
            shown.append(any(words in str(note) for words in check.note_words for note in result.skipped_checks))
    assert shown and any(shown)


@pytest.fixture(scope="module")
def finding_runs(tmp_path_factory):
    return run_all(tmp_path_factory.mktemp("kinds"))


def test_every_finding_of_the_finding_projects_is_made_for_its_file_s_language(finding_runs):
    """A finding on a file no language reads (an R artifact, a .csv) is the project's language's"""
    from conformance.finding_projects import project_of
    project_language = {"py": "python", "r": "r"}

    def language_of(path, key):
        found = next((language for language, suffixes in EXTENSION_MAP.items() if Path(path).suffix in suffixes), None)
        return found or project_language[project_of(key) if isinstance(key, str) else key[1]]
    seen = set()
    for variant in ("plain", "baseline"):
        for key, result in finding_runs[variant].items():
            for v in result.violations:
                if v.type not in ("file", "path"):
                    language = language_of(v.file, key)
                    assert made_for(v.type, language), (v.type, v.file)
                    seen.add(v.type)
    assert seen == set(NAMES) - {"file", "path"}


@pytest.fixture(scope="module")
def per_language(tmp_path_factory):
    """language -> the types of a missing file, of a path outside the project, and of code that does not parse or
    cannot be decoded (a NUL in its code: line R-F, every language)"""
    base = tmp_path_factory.mktemp("per_language")
    root = _write(base / "project", {".headrace/rules.yaml": "language: [" + ", ".join(LANGUAGE_NAMES) + "]\n",
                                     "src/keep.py": "VALUE = 1\n"})
    found = {}
    with inside(root):
        guard = quiet(Headrace, str(root))
        for language in LANGUAGE_NAMES:
            suffix = sorted(EXTENSION_MAP[language])[0]
            _write(base, {f"outside/x{suffix}": "x\n"})
            missing = quiet(guard.check_file, f"src/missing{suffix}")
            outside = quiet(guard.check_file, f"../outside/x{suffix}")
            broken = quiet(guard.check_new_code, f"src/broken{suffix}", "def broken(:\n    return 1\n")
            nul = quiet(guard.check_new_code, f"src/nul{suffix}", ("<?php\n" if language == "php" else "") + "x\x00\n")
            found[language] = ({v.type for v in missing.violations}, {v.type for v in outside.violations},
                               {v.type for v in broken.violations} | {v.type for v in nul.violations})
        # A file over the cap on a source file, the cap lowered through the one table of file kinds (repair/rc2)
        with pytest.MonkeyPatch.context() as patch:
            from headrace import repository_files
            patch.setitem(repository_files.FILE_KINDS, "source",
                          repository_files.FILE_KINDS["source"]._replace(cap=64))
            for language in LANGUAGE_NAMES:
                suffix = sorted(EXTENSION_MAP[language])[0]
                _write(base, {f"project/src/big{suffix}": "x\n" * 64})
                over_cap = quiet(guard.check_file, f"src/big{suffix}")
                found[language] += ({v.type for v in over_cap.violations},)
    return found


@pytest.mark.parametrize("language", LANGUAGE_NAMES)
def test_file_path_and_parse_error_by_language(language, per_language):
    missing, outside, broken, over_cap = per_language[language]
    assert ("file" in missing) == made_for("file", language) == True  # noqa: E712
    assert ("path" in outside) == made_for("path", language) == True  # noqa: E712
    # Code that does not parse (Python), or a file over the cap on a source file (every language)
    assert ("parse_error" in broken | over_cap) == made_for("parse_error", language)
    assert ("parse_error" in over_cap) == made_for("parse_error", language)
