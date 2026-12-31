"""The recognized forms of every language (design K13, "The two test forms" and the frame L0; the lead's ruling of
2026-12-22, points 4 and 9): for each language and each kind of fact its recognizer reads, small programs that put a
sentinel in the form, with whether the program records the sentinel ("recorded") or not ("not recorded"); or one row
saying the kind does not occur in the language (or that Headrace reads no such fact of it), with its reason.

The rows are kept one file per family of the table of languages (tests/conformance/recognized_forms_<family>.py), as
the lexical forms are (tests/conformance/lexical_forms.py), so that a line that mends one family's recognizer flips
rows in its own family's file and adds none elsewhere. This module holds the form of a row, the kinds, the roads and
the guard's helpers, and gathers the families' rows into ROWS; the family files are read through it.

A row is asked through the product's own roads, never a road of the table's (tests/test_recognized_forms.py): the scan
of a one-file project (Headrace.project_map, the scan of scanning.ProjectScanning: the file's entry and its imports),
Headrace.check_file, and Headrace.check_new_code with the source as text. A row names the roads that read its form (design K13,
"The two test forms"; its `roads`, by default the roads READS gives its kind), and every road the row names is asked, one answer required (two roads to one answer give one answer). On
the scan road a sentinel is recorded when the file's entry or its imports hold it; on a check road, when a finding's
message or suggestion, or a note of skipped_checks, holds it (a row's rules make the form give a finding: a name the
built-in naming flags, a package forbidden_packages names).

Kinds: `declaration` (a declaration the language's grammar has is recorded), `import` (an import is recorded), `scope`
(a declaration in a nested scope, a method in a class or a type's body, is recorded with it), `directive` (a directive
read only from a comment or from its own syntax: a generated-file comment, a `# noqa`) and `literal_value` (the value
of a literal the reader records, as the language decodes it).

Known exceptions are rows too, with expected set to what the program records today and the reason in `note`, which
names the ledger row that turns it."""
import importlib
from typing import Dict, List, NamedTuple, Optional, Set, Tuple

KINDS = ("declaration", "import", "scope", "directive", "literal_value")
ROADS = ("scan", "check_file", "check_new_code")
# The roads that read each kind where a row names none of its own: a declaration, an import and a scope's members are
# kept by the scan and read by the checks (naming, size, forbidden packages); a directive is read by the checks
# (naming of a generated file, unused imports); a literal's value by the scan (the imports it gives). A row whose form
# is read on other roads names them (its `roads`), with the reason in its note: the size check's count of a class, a
# check finding of a literal's value
READS: Dict[str, Tuple[str, ...]] = {"declaration": ROADS, "import": ROADS, "scope": ROADS,
                                     "directive": ("check_file", "check_new_code"), "literal_value": ("scan",)}
# The file each language's rows are written to, in a project of its first root marker (conformance.languages.MARKERS)
PATHS = {"python": "src/m.py", "javascript": "src/m.js", "typescript": "src/m.ts", "go": "m.go",
         "java": "src/main/java/M.java", "kotlin": "src/main/kotlin/M.kt", "rust": "src/lib.rs", "php": "src/M.php",
         "csharp": "M.cs", "swift": "Sources/App/M.swift", "cpp": "src/main.cpp", "r": "R/m.R"}
# The rules every row's project has: the row's language, and no test-file check (no row is about test files)
RULES = "language: {language}\ntest_presence:\n  enabled: false\n"


class Row(NamedTuple):
    language: str
    kind: str
    name: str
    source: Optional[str]  # None: the kind does not occur in the language, or Headrace reads no such fact of it
    sentinel: str = ""
    expected: str = ""  # "recorded" or "not recorded"
    note: str = ""  # the specification's section, or the ruling a known exception rests on, with its ledger row
    rules: str = ""  # rules added to RULES, so that the form gives a finding on a check road
    roads: Tuple[str, ...] = ()  # the roads that read the row's form, where they are not READS[kind]; every one is asked


def _absent(language: str, kind: str, why: str, name: str = "not in the language") -> Row:
    """A row of a kind that does not occur in the language, or that Headrace reads no fact of; its reason in note"""
    return Row(language, kind, name, None, note=why)


def roads(row: Row) -> Tuple[str, ...]:
    """The roads the row is asked on: every road that reads its form (the row's own, else its kind's)"""
    return row.roads or READS[row.kind]


def families() -> List[str]:
    """The families of the table of languages, each of which has its file of rows"""
    from headrace.language_table import FAMILY_ROWS
    return [row.name for row in FAMILY_ROWS]


def family_module(family: str):
    """The file of rows of a family (tests/conformance/recognized_forms_<family>.py)"""
    return importlib.import_module(f"conformance.recognized_forms_{family}")


ROWS: List[Row] = [row for family in families() for row in family_module(family).ROWS]


def languages() -> List[str]:
    """The languages of the table of languages (language_table.ROWS, read when asked)"""
    from headrace import language_table
    return [row.name for row in language_table.ROWS]


def missing_pairs(languages_read: List[str], rows: List[Row]) -> List[Tuple[str, str]]:
    """The (language, kind) pairs that have no row"""
    have: Set[Tuple[str, str]] = {(row.language, row.kind) for row in rows}
    return [(language, kind) for language in languages_read for kind in KINDS if (language, kind) not in have]


def project_files(row: Row) -> Dict[str, str]:
    """The files of the row's one-file project: its language's first root marker (with that marker's sample files),
    the rules, and the row's source at its language's path"""
    from conformance.languages import MARKERS
    files = dict(next(iter(MARKERS[row.language].values())))
    files[".headrace/rules.yaml"] = RULES.format(language=row.language) + row.rules
    files[PATHS[row.language]] = row.source
    return files


def scan_text(project_map: dict, path: str) -> str:
    """What the scan keeps of the file at path: its entry and its imports, as text"""
    import json
    entries = [entry for entry in project_map.get("files", []) if entry.get("path") == path]
    imports = project_map.get("imports", {}).get(path, [])
    return json.dumps(entries, ensure_ascii=False) + "\n" + json.dumps(imports, ensure_ascii=False)


def check_text(result) -> str:
    """What a check result says of the file: its findings' messages and suggestions, and its skipped_checks"""
    said = [part for violation in result.violations for part in (violation.message, violation.suggestion)]
    return "\n".join(said + list(result.skipped_checks))


def by_language() -> Dict[str, List[Row]]:
    found: Dict[str, List[Row]] = {}
    for row in ROWS:
        found.setdefault(row.language, []).append(row)
    return found
