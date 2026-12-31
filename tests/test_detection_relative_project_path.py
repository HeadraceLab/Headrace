"""A path detection hands the one reader is relative to the project's root, decided in one place (line R-C; the lead's
ruling 1 of brief w75 on F1 of the fifth look). The Python API keeps a relative project path as given
(Headrace("proj")); a reader that is handed a path already joined to that root joins it again and looks at
proj/proj/W.sln. So every read detection makes (a solution's projects at the root and below it, composer.json's
autoload table) is tried with the project spelled relative, as "." and absolute: the detected languages are the same
(main e92897a5's), and a refusal is named by the same path in the project."""
from pathlib import Path

import pytest

from headrace.detected_languages import detect_languages
from headrace.detection import detect_language
from headrace.repository_files import FILE_KINDS
from headrace.result_notes import check_in_hand

SPELLINGS = ["relative", "dot", "absolute"]


def _spelled(tmp_path: Path, monkeypatch, spelling: str) -> Path:
    """The project tmp_path/proj as the API would be given it, the working directory set to match"""
    if spelling == "relative":
        monkeypatch.chdir(tmp_path)
        return Path("proj")
    if spelling == "dot":
        monkeypatch.chdir(tmp_path / "proj")
        return Path(".")
    return tmp_path / "proj"


def _write(root: Path, files: dict) -> None:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if text is None:
            path.mkdir()
        else:
            path.write_text(text, encoding="utf-8")


CPP_SOURCES = {f"src/a{i}.cpp": f"int f{i}() {{ return 0; }}\n" for i in range(3)}
SOLUTION_OF_VCXPROJ = 'Project("{8BC9CEB8}") = "W", "W\\W.vcxproj", "{1}"\nEndProject\n'

# layout -> (detect_language's answer on main e92897a5, the languages detect_languages gives there)
HONEST = {
    # a C++ project marked by its solution alone (the look's probe_relpath)
    "cpp-by-solution": ({"W.sln": SOLUTION_OF_VCXPROJ, **CPP_SOURCES}, "cpp", ("cpp",)),
    # a PHP project marked by composer.json's autoload table beside a package.json (the strong PHP marker comes first)
    "php-by-autoload": ({"composer.json": '{"autoload": {"psr-4": {"App\\\\": "src/"}}}\n', "package.json": "{}\n",
                         "src/A.php": "<?php\nclass A {}\n", "src/B.php": "<?php\nclass B {}\n"}, "php", ("php",)),
}


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("case", sorted(HONEST))
def test_the_languages_of_an_honest_project_do_not_depend_on_how_its_path_is_spelled(tmp_path, monkeypatch,
                                                                                    case, spelling):
    """A project marked by a file detection reads (a solution naming a .vcxproj; composer.json's autoload table) is
    detected as main detects it, the project given relative, as "." or absolute; through the Python API too"""
    from headrace import Headrace
    files, language, languages = HONEST[case]
    _write(tmp_path / "proj", files)
    project = _spelled(tmp_path, monkeypatch, spelling)
    with check_in_hand() as collected:
        assert detect_language(project, gitignore=None) == language
        assert detect_languages(project, gitignore=None).languages == languages
    assert collected.notes() == ()
    assert Headrace(str(project)).languages == languages


SOLUTION_WORDS = FILE_KINDS["solution"].what
# layout (None: a directory) -> the note detection keeps for it, by its path in the project
ODD = {
    # an odd solution at the root beside a CMakeLists.txt: the strong C++ step reads it (the look's probe_dot_note)
    "solution-at-the-root": ({"W.sln": None, "CMakeLists.txt": "project(x)\n", **CPP_SOURCES},
                             f"cannot read W.sln: not a regular file; {SOLUTION_WORDS}"),
    # an odd solution one level below a root without a marker: the C++ fallback below the root reads it
    "solution-below-the-root": ({"svc/W.sln": None, "svc/a.cpp": "int a;\n"},
                                f"cannot read svc/W.sln: not a regular file; {SOLUTION_WORDS}"),
    # an odd composer.json: the strong PHP step reads it for its autoload table
    "composer-at-the-root": ({"composer.json": None, "src/A.php": "<?php\nclass A {}\n"},
                             f"cannot read composer.json: not a regular file; {FILE_KINDS['detect_composer'].what}"),
}


@pytest.mark.parametrize("spelling", SPELLINGS)
@pytest.mark.parametrize("case", sorted(ODD))
def test_an_odd_file_detection_reads_is_named_by_its_path_in_the_project_however_the_project_is_spelled(
        tmp_path, monkeypatch, case, spelling):
    """An odd entry detection reads is refused and named once by its path from the project's root (the lead's ruling 3
    of brief w73): not passed over in silence for a relative project, not named ./W.sln for "." """
    files, note = ODD[case]
    _write(tmp_path / "proj", files)
    project = _spelled(tmp_path, monkeypatch, spelling)
    with check_in_hand() as collected:
        detect_languages(project, gitignore=None)
    assert collected.notes() == (note,), collected.notes()
