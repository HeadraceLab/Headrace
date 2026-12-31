"""A language chosen by counted files is chosen at a tie by an order, and the documents say which (queue note N428,
from the second look at q31 of 2026-11-29; the review of ca6600a9, H2: the order is each language's FIRST place in
the detection table, so PHP found by a plain composer.json and R found by renv.lock come before Go and Rust).

Every pair of languages of two families at a tie is run, in both placements on disk: below a root without a marker
and without Python files, two sub-projects of two source files each (each language by every marker that confirms it
below the root), and, with scan.detect_by_files, two directories of source files without markers. The winner of each
run is held to the order the document sentence names (GUIDE.md and CONFIG.md, "at a tie, the first of them in this
order: ..."), and the runs themselves must be one order (the same winner in both placements). One more file decides
before the order. Every sentence of GUIDE.md, CONFIG.md and docs/API.md that chooses the primary or the reach of the
shared rules by a count of files names the order of a tie.
"""
import itertools
import re
from pathlib import Path

import pytest

from headrace import Headrace
from headrace.languages import language_family

ROOT = Path(__file__).resolve().parents[1]
DOCUMENTS = ("README.md", "docs/GUIDE.md", "CONFIG.md", "docs/API.md")
CHOICE = re.compile(r"\b(?:primary|reaches)\b")
BY_COUNT = re.compile(r"\b(?:more|most)\b[^.;]{0,40}\bfiles\b")
TIE = re.compile(r"\bat a tie\b")
ORDER = re.compile(r"at a tie, the first of them in this order: ([^;()]+?)(?:, whichever|\)|\.|;)")
# The names the documents give a language or a family, as the runs report them (a language, or the family for the
# runs by files)
NAMES = {"C#": "csharp", "Swift": "swift", "C++": "cpp", "PHP": "php", "R": "r", "Go": "go", "Kotlin": "kotlin",
         "Java": "java", "Rust": "rust", "Python": "python", "JavaScript and TypeScript": "js", "Java and Kotlin": "jvm"}
SUFFIX = {"csharp": ".cs", "swift": ".swift", "cpp": ".cpp", "php": ".php", "r": ".R", "go": ".go", "kotlin": ".kt",
          "java": ".java", "rust": ".rs", "js": ".js", "jvm": ".java"}


def _sources(language, directory, count):
    return {f"{directory}/m{i}{SUFFIX[language]}": "x\n" for i in range(count)}


# A sub-project of each language by each marker that confirms it below the root: (language, markers, the directory of
# its sources)
SUBPROJECTS = {
    "csharp": ("csharp", {"App.csproj": '<Project Sdk="Microsoft.NET.Sdk"></Project>\n'}, "."),
    "swift": ("swift", {"Package.swift": "// swift-tools-version:5.5\n"}, "Sources/a"),
    "cpp": ("cpp", {"CMakeLists.txt": "project(a)\n"}, "src"),
    "php-autoload": ("php", {"composer.json": '{"autoload": {"psr-4": {"A\\\\": "src/"}}}\n'}, "src"),
    "php-plain": ("php", {"composer.json": "{}\n"}, "src"),
    "r-description": ("r", {"DESCRIPTION": "Package: p\n"}, "R"),
    "r-renv": ("r", {"renv.lock": "{}\n"}, "R"),
    "go": ("go", {"go.mod": "module m\n"}, "."),
    "kotlin": ("kotlin", {"build.gradle.kts": "\n"}, "src/main/kotlin"),
    "java": ("java", {"pom.xml": "<project/>\n"}, "src/main/java"),
    "rust": ("rust", {"Cargo.toml": '[package]\nname = "c"\nversion = "0.1.0"\n'}, "src"),
}
FAMILIES_BY_FILES = ("csharp", "swift", "cpp", "php", "r", "js", "go", "jvm", "rust")


def _write(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    return root


def _subproject(name, at, count):
    language, markers, sources = SUBPROJECTS[name]
    files = {f"{at}/{marker}": text for marker, text in markers.items()}
    files.update(_sources(language, f"{at}/{sources}", count))
    return files


def _primary(root, first, second, counts=(2, 2)):
    _write(root, {**_subproject(first, "a/one", counts[0]), **_subproject(second, "z/two", counts[1])})
    return Headrace(str(root)).language


def _by_files(root, first, second):
    files = {".headrace/rules.yaml": "layers: []\nscan:\n  detect_by_files: true\n"}
    files.update(_sources(first, "a/b/c", 2))  # three levels down: no R script near the root decides
    files.update(_sources(second, "z/y/x", 2))
    _write(root, files)
    return language_family(Headrace(str(root)).language)


def _documented(name, kind):
    """The orders the sentences of a document name for a tie (kind: "markers", without Python, or "files", with it)"""
    text = (ROOT / name).read_text(encoding="utf-8")
    orders = [[NAMES[word] for word in re.split(r", | and (?!TypeScript|Kotlin)", m.group(1).replace(", and ", ", "))]
              for m in ORDER.finditer(text)]
    found = [order for order in orders if ("python" in order) == (kind == "files")]
    assert found, f"{name} names no order of a tie for the choice by {kind}"
    return found


PAIRS = [(a, b) for a, b in itertools.combinations(SUBPROJECTS, 2)
         if language_family(SUBPROJECTS[a][0]) != language_family(SUBPROJECTS[b][0])]


@pytest.mark.parametrize("first, second", PAIRS)
def test_every_pair_at_a_tie_follows_the_documented_order(tmp_path, first, second):
    winners = {_primary(tmp_path / "ab", first, second), _primary(tmp_path / "ba", second, first)}
    assert len(winners) == 1, f"the placement decides: {winners}"
    a, b = SUBPROJECTS[first][0], SUBPROJECTS[second][0]
    for name in ("docs/GUIDE.md", "CONFIG.md"):
        for order in _documented(name, "markers"):
            assert winners == {a if order.index(a) < order.index(b) else b}, (name, winners, order)


@pytest.mark.parametrize("first, second", list(itertools.combinations(FAMILIES_BY_FILES, 2)))
def test_every_pair_of_families_by_their_files_follows_the_documented_order(tmp_path, first, second):
    winners = {_by_files(tmp_path / "ab", first, second), _by_files(tmp_path / "ba", second, first)}
    assert len(winners) == 1, f"the placement decides: {winners}"
    for order in _documented("CONFIG.md", "files"):
        assert winners == {first if order.index(first) < order.index(second) else second}, (winners, order)


@pytest.mark.parametrize("first, second", [("go", "php-plain"), ("rust", "r-renv"), ("go", "rust")])
def test_more_files_decide_before_the_order(tmp_path, first, second):
    assert _primary(tmp_path / "x", first, second, (3, 2)) == SUBPROJECTS[first][0]
    assert _primary(tmp_path / "y", first, second, (2, 3)) == SUBPROJECTS[second][0]


def _sentences():
    for name in DOCUMENTS:
        for number, line in enumerate((ROOT / name).read_text(encoding="utf-8").splitlines(), 1):
            # a clause ends at a full stop or a semicolon, but for the one that gives the order of a tie
            for sentence in re.split(r"(?<=[.])\s+(?=[A-Z(`])|;\s(?!at a tie)", line):
                if CHOICE.search(sentence) and BY_COUNT.search(sentence):
                    yield f"{name}:{number}", sentence


def test_the_documents_choose_by_counts_in_some_sentence():
    """The guard below does not go quiet: the sentences it reads are there"""
    assert len(list(_sentences())) >= 3


def test_every_sentence_that_chooses_by_counts_names_the_order_of_a_tie():
    untold = [f"{where}: {sentence[:160]}" for where, sentence in _sentences() if not TIE.search(sentence)]
    assert not untold, "\n".join(untold)
