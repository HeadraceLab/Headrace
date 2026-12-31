"""The documentation of the detection order (detection.py): the module docstring holds the order of DETECTION_ORDER
in words, every marker, the weak C++ steps and the fallbacks, and detect_language's docstring is about the function
and points to it (self-compliance design E-rest, the detect_language section). The names are read through the module,
so each test fails on its own."""
import re

from headrace import detection, utils

# The name the order sentence gives each language of DETECTION_ORDER
NAMES = {"python": "Python", "csharp": "C#", "swift": "Swift", "cpp": "C++", "php": "PHP", "r": "R",
         "javascript": "JavaScript", "go": "Go", "kotlin": "Kotlin", "java": "Java", "rust": "Rust"}


def _module_doc() -> str:
    return " ".join(detection.__doc__.split())


def _order_sentence() -> str:
    doc = _module_doc()
    start = doc.index("The detection order of detect_language: Look for the markers of ")
    return doc[start:doc.index(" in that order, stopping at the first hit", start)]


def test_the_order_sentence_names_the_languages_in_the_order_of_the_table():
    """Planted change: Kotlin and Java swapped in the module docstring"""
    sentence, position = _order_sentence(), 0
    for language, _ in detection.DETECTION_ORDER:
        hit = re.compile(r"(?<![\w#+])" + re.escape(NAMES[language]) + r"(?= \(|,| again)").search(sentence, position)
        assert hit, (language, sentence[position:position + 80])
        position = hit.end()


def test_the_module_docstring_holds_every_part_of_the_detection_order():
    """Planted change: the opening of the fallbacks paragraph left out of the module docstring"""
    doc = _module_doc()
    for part in ("Three C++ steps are weak", "R: a regular file DESCRIPTION", "C#: a *.csproj in the root",
                 "Swift: a Package.swift file in the root", "C++: the build files are programs",
                 "PHP: a composer.json whose JSON holds an autoload", "When none match: tsconfig.json alone means "):
        assert part in doc, part
    assert doc.endswith("never over a family confirmed below the root), or Python.")
    assert doc.index("DETECTION_ORDER is the table") < doc.index("The detection order of detect_language:")


def test_the_function_docstring_points_to_the_module_docstring():
    """Planted change: the pointer sentence left out of detect_language's docstring"""
    doc = " ".join(detection.detect_language.__doc__.split())
    assert doc.startswith("Detect the project language from markers in the project root; the result is always one of "
                          "the languages this tool supports. The markers, their order and the fallbacks are the module "
                          "docstring's detection order (DETECTION_ORDER holds one predicate per entry).")
    assert "Look for the markers of" not in doc and "When none match" not in doc
    assert "(e.g. Fortran) are not used as markers" in doc
    assert doc.endswith("while the markers count whatever .gitignore says (source_walk.is_configuration_name).")


def test_utils_offers_the_same_function():
    assert utils.detect_language is detection.detect_language
    assert utils.DETECTION_ORDER is detection.DETECTION_ORDER
