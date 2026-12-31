"""Language scope of the public text: the public documents name Python, JavaScript/TypeScript, Go, Java, Kotlin,
Rust, PHP, C#, Swift, C++ and R, and more languages will be added in later versions.

- The GUIDE "Supported languages" table has exactly the Python, JavaScript, TypeScript, Go, Java, Kotlin, Rust, PHP,
  C#, Swift, C++ and R rows and states that more languages will be added in later versions;
- the public documents (README, CONFIG.md and docs/) do not mention other languages by name, project marker file,
  extension or build system (the Java, Kotlin, Rust, PHP, C#, Swift and C++ ones, such as `pom.xml`, Gradle,
  `Cargo.toml`, `composer.json`, `.csproj`, `Package.swift`, `CMakeLists.txt`, `.java`, `.kt`, `.kts`, `.rs`,
  `.php`, `.cs`, `.swift`, `.cpp` and `.h`, are public); C stays outside the public list, and the guard rejects it
  as a language word (C language, C headers, C sources, plain C, `.c`) while C++ and its tool names (CMake, Meson,
  Bazel, vcpkg, Conan, GoogleTest, Catch2, doctest, clang-tidy, `NOLINT`, `compile_commands.json`) are allowed, and so
  are R and its files and tools (`.R`, `.Rmd`, `.qmd`, `DESCRIPTION`, `renv.lock`, `_targets.R`, testthat, lintr);
- the GUIDE and docs/API.md give python, javascript, typescript, go, java, kotlin, rust, php, csharp, swift, cpp and r
  as `--language` values, and so does `headrace check --help`;
- behavior is unchanged: the command line accepts every value, and every value it accepts is public (no value is
  left unpublished).
"""
import argparse
import re
from pathlib import Path

import pytest

from headrace import cli
from headrace.checkers.base import language_for_path
from headrace.utils import detect_language

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "docs/GUIDE.md").read_text(encoding="utf-8")
API = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")

PUBLIC_LANGUAGES = ["Python", "JavaScript", "TypeScript", "Go", "Java", "Kotlin", "Rust", "PHP", "C#", "Swift",
                    "C++", "R"]
PUBLIC_VALUES = ["python", "javascript", "typescript", "go", "java", "kotlin", "rust", "php", "csharp", "swift",
                 "cpp", "r"]
ALL_VALUES = {"python", "javascript", "typescript", "rust", "go", "java", "swift", "kotlin", "csharp", "cpp", "php",
              "r"}

# Wording that must not appear in the public documents: other language names, --language values, project
# marker files, extensions and build systems
OTHER_LANGUAGE_TOKENS = {
    "C language": r"\bC[\s-]*language\b",
    # C as a language word: C stays outside the public list while C++ is public ("C++ headers" is not caught, since
    # the plus signs stand between the letter and the space)
    "C files": r"\bC\s+(?:language|headers?|sources?|code|files?|projects?|compilers?)\b",
    "plain C": r"\b(?:plain|pure|ANSI)\s+C\b",
    "`.c`": r"`\.c`",
    # the other languages of the Java virtual machine, which a description of the Java and Kotlin checks could name
    "Scala": r"\bScala\b", "Groovy": r"\bGroovy\b",
    # "C family" and "C-family" name the C language as the head of a family of languages (C# and C++ are public, C is
    # not); the module name c_family.py, with its underscore, is not caught
    "C family": r"\b[Cc][-\s]family\b", "C-family": r"\b[Cc][-\s]family\b",
    # the library behind the libc crate names that language as well
    "C library": r"\bC\s+(?:standard\s+)?library\b",
    ".scala": r"\.scala\b", ".groovy": r"\.groovy\b",
    # the grammar package of that language, and not tree-sitter-c-sharp or tree-sitter-cpp, the grammars of the extra
    "tree-sitter-c": r"tree-sitter-c(?![-\w])",
    # more languages outside the public list, capitalised as in prose (the lead's ruling of 2026-12-01 on so-answers)
    "Ruby": r"\bRuby\b",
    "Perl": r"\bPerl\b",
    "Lua": r"\bLua\b",
    "Julia": r"\bJulia\b",
    "Haskell": r"\bHaskell\b",
    "Erlang": r"\bErlang\b",
    "Elixir": r"\bElixir\b",
    "OCaml": r"\bOCaml\b",
    "Dart": r"\bDart\b",
    "Clojure": r"\bClojure\b",
    "Fortran": r"\bFortran\b",
    "COBOL": r"\bCOBOL\b",
    "Lisp": r"\bLisp\b",
    "Prolog": r"\bProlog\b",
    "Smalltalk": r"\bSmalltalk\b",
    "Racket": r"\bRacket\b",
    "Raku": r"\bRaku\b",
    "Tcl": r"\bTcl\b",
    "MATLAB": r"\bMATLAB\b",
    "Objective-C": r"\bObjective\-C\b",
}

# A lower-case name of a language outside the public list, such as a program's file name (the lead's ruling of
# 2026-12-01 on so-answers, the second finding of class F there): caught as a whole word inside a code span or beside
# a word that names a program or its code. Shells (sh, bash, cmd, powershell) are no language here; go, swift and r
# are public, and node, deno and Rscript run public languages.
LOWER_CASE_NAMES = ("ruby", "perl", "lua", "luajit", "scala", "groovy", "julia", "tclsh", "tcl", "elixir", "erlang",
                    "haskell", "ocaml", "dart", "clojure", "fortran", "cobol", "lisp", "prolog", "smalltalk", "racket",
                    "raku", "matlab")
_NAME = r"\b(" + "|".join(LOWER_CASE_NAMES) + r")\b"
_SPAN = re.compile(r"`([^`]+)`")
_BESIDE = re.compile(_NAME + r"`?\s+(?:interpreters?|programs?|runtimes?|scripts?|code|sources?|files?|projects?)\b"
                     r"|\b(?:interpreters?|programs?|runtimes?)\s+(?:such\s+as\s+|like\s+|named\s+)?`?" + _NAME)


def lower_case_names(line):
    """The lower-case names of other languages in one line (LOWER_CASE_NAMES)"""
    found = {word for span in _SPAN.findall(line) for word in re.findall(_NAME, span)}
    return sorted(found | {match.group(1) or match.group(2) for match in _BESIDE.finditer(line)})


def public_docs():
    return [ROOT / "README.md", ROOT / "CONFIG.md", *sorted((ROOT / "docs").glob("*.md"))]


def other_language_hits(texts):
    """Other-language wording found in {document name: text}, as [(document name, line number, token)]."""
    hits = []
    for name, text in texts.items():
        for lineno, line in enumerate(text.splitlines(), 1):
            for token, pattern in OTHER_LANGUAGE_TOKENS.items():
                if re.search(pattern, line):
                    hits.append((name, lineno, token))
            hits.extend((name, lineno, word) for word in lower_case_names(line))
    return hits


def _section(title):
    m = re.search(rf"^## {re.escape(title)}\n(.*?)(?=^## )", README, re.S | re.M)
    assert m, f"GUIDE has no \"{title}\" section"
    return m.group(1)


def _table_languages():
    rows = [line.strip().strip("|").split("|")[0].strip()
            for line in _section("Supported languages").splitlines() if line.startswith("|")]
    return rows[2:]


def _values_after(text, marker):
    return re.findall(r"`([a-z]+)`", text.split(marker, 1)[1])


# ---------- Public documents ----------

def test_public_docs_name_only_public_languages():
    texts = {doc.relative_to(ROOT).as_posix(): doc.read_text(encoding="utf-8") for doc in public_docs()}
    hits = other_language_hits(texts)
    assert not hits, ("other languages are mentioned in the public documents (they go public in later versions):\n"
                      + "\n".join(f"{name}:{lineno} {token}" for name, lineno, token in hits))


@pytest.mark.parametrize("token", sorted(OTHER_LANGUAGE_TOKENS))
def test_other_language_token_is_caught(token):
    """Mutation check: append a sentence with the token to each public document; the guard must catch it."""
    for doc in public_docs():
        name = doc.relative_to(ROOT).as_posix()
        mutated = doc.read_text(encoding="utf-8") + f"\nThis tool also handles {token} source files.\n"
        tokens = {hit[2] for hit in other_language_hits({name: mutated})}
        assert token in tokens, f"the guard missed \"{token}\" appended to {name}"


@pytest.mark.parametrize("text", [
    "Layer dependencies, naming, duplicate function names and the test-file check support Python and JavaScript/TypeScript.",
    "Pass (`go_ahead` is true) requires: no error-level violations",
    "Report formats are markdown, json and html; styles are in `report.css` and tables in `index.html`",
    "the accepted values are `python`, `javascript`, and `typescript`",
    "tree-sitter provides function length (lines) alone; tests use phpunit-style naming",
    "Go-ahead requires a risk score below the go-ahead threshold",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, and `kotlin`",
    "a `pom.xml`, `build.gradle` or `build.gradle.kts` marks a Java or Kotlin project; `.kts` files are not scanned",
    "`UserService.java` and `UserService.kt` are tested by `UserServiceTest.kt` under `src/test/kotlin`",
    "`c_family.py` holds the declaration-level statement walker that the Java rules use",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, and `rust`",
    "a `Cargo.toml` marks a Rust project; `src/lib.rs` is tested by `tests/lib.rs`, and `rust_standard` follows the "
    "rustc lint conventions",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, and `php`",
    "a `composer.json` with an `autoload` table marks a PHP project; `src/User.php` is tested by `tests/UserTest.php`, "
    "`php_standard` follows PSR-1 and PSR-12, and `php_symbols.py` and `php_packages.py` read the code",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, and `swift`",
    "a `*.csproj`, or a `*.sln` or `*.slnx` naming one, marks a C# project; `src/App/Order.cs` is tested by "
    "`tests/App.Tests/OrderTests.cs`, `Form1.Designer.cs` and `*.g.cs` are generated, `csharp_standard` follows the "
    ".NET naming guidelines, `csharp_symbols.py` and `csharp_projects.py` read the code, and the extra installs "
    "`tree-sitter-c-sharp`",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, "
    "and `swift`",
    "a `Package.swift`, or an `*.xcodeproj` or `*.xcworkspace` directory with a `.swift` file close to the root, marks "
    "a Swift project; `Sources/App/Order.swift` is tested by `Tests/AppTests/OrderTests.swift`, `Model.pb.swift` is "
    "generated, `swift_standard` follows the Swift API Design Guidelines, `swift_symbols.py` and `swift_packages.py` "
    "read the code, and the extra installs `tree-sitter-swift`",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, "
    "`swift`, and `cpp`",
    "a `CMakeLists.txt`, `meson.build`, `conanfile.py`, `vcpkg.json`, `MODULE.bazel` or `*.vcxproj` marks a C++ "
    "project; `src/order.cpp` and `include/app/order.h` are tested by `tests/order_test.cpp`, `.h` headers and the "
    "`.ipp` parts are C++, `moc_window.cpp` and `*.pb.cc` are generated, `cpp_standard` follows the clang-tidy "
    "`readability-identifier-naming` styles, a `NOLINT` comment and `compile_commands.json` are read, GoogleTest, "
    "Catch2 and doctest heads are test code, `cpp_symbols.py` and `cpp_projects.py` read the code, and the extra "
    "installs `tree-sitter-cpp`; C++ headers and C++ sources",
    "the accepted values are `python`, `javascript`, `typescript`, `go`, `java`, `kotlin`, `rust`, `php`, `csharp`, "
    "`swift`, `cpp`, and `r`",
    "a `DESCRIPTION`, `renv.lock`, `_targets.R` or `*.Rproj` marks an R project; `R/clean.R` is tested by "
    "`tests/testthat/test-clean.R`, the R chunks of `.Rmd` and `.qmd` documents are read, `RcppExports.R` is "
    "generated, `r_standard` follows the tidyverse style guide, a lintr `# nolint` comment is read, and "
    "`r_symbols.py` and `r_packages.py` read the code; the compiled code of a package",
], ids=["languages", "go_ahead", "report-formats", "language-values", "tree-sitter", "go-ahead-term",
        "jvm-language-values", "jvm-markers", "jvm-extensions", "c-family-module", "rust-language-values",
        "rust-markers", "php-language-values", "php-markers", "csharp-language-values", "csharp-markers",
        "swift-language-values", "swift-markers", "cpp-language-values", "cpp-markers", "r-language-values",
         "r-markers"])
def test_public_wording_is_not_flagged(text):
    """Words such as JavaScript, `go_ahead`, `.css` and `.html` are not about other languages and must not be flagged."""
    assert other_language_hits({"x.md": text}) == []


# ---------- lower-case names (the lead's ruling of 2026-12-01 on so-answers: the second finding of class F) ----------

@pytest.mark.parametrize("text, name", [
    ("the programs `python`, `ruby`, `perl` and `lua` run what they are given", "ruby"),
    ("the programs `python`, `ruby`, `perl` and `lua` run what they are given", "perl"),
    ("the programs `python`, `ruby`, `perl` and `lua` run what they are given", "lua"),
    ("run it with `scala -e`", "scala"), ("a groovy interpreter", "groovy"), ("programs such as julia", "julia"),
    ("the tclsh program", "tclsh"), ("`haskell` code", "haskell"), ("an erlang runtime", "erlang"),
    ("This tool also handles Ruby source files.", "Ruby"), ("Perl scripts", "Perl"), ("Lua code", "Lua"),
])
def test_a_name_of_another_language_in_lower_or_upper_case_is_caught(text, name):
    assert name in {hit[2] for hit in other_language_hits({"x.md": text})}, other_language_hits({"x.md": text})


@pytest.mark.parametrize("text", [
    "go ahead and run the check", "a swift answer", "`go`, `swift` and `r` are accepted", "the program `Rscript`",
    "the go program", "a swift program", "a shell, `sh`, `bash`, `cmd`, or `powershell`, followed by `-c`",
    "`pwsh` and `powershell` are not shells here", "names in PascalCase", "the `node` and `deno` programs",
    "a lowercase word such as darts or rubyish", "the interpreters of the languages Headrace checks",
])
def test_lower_case_words_that_name_no_other_language_are_not_flagged(text):
    assert other_language_hits({"x.md": text}) == []


# ---------- GUIDE "Supported languages" ----------

def test_languages_table_lists_public_languages_only():
    assert _table_languages() == PUBLIC_LANGUAGES


def test_languages_section_promises_more_languages_later():
    section = _section("Supported languages")
    sentences = re.split(r"(?<=[.;])\s+|\n", section)
    assert any("More languages" in s and "later versions" in s for s in sentences), \
        "the \"Supported languages\" section should state that more languages will be added in later versions"
    paragraphs = [p.strip() for p in section.split("\n\n") if p.strip() and p.strip() != "---"]
    assert paragraphs[-1] == "More languages will be added in later versions.", \
        "the sentence is a paragraph of its own at the end of the section, not mixed in with the parsing details"


def test_readme_language_values_are_public_only():
    sentence = next(s for s in _section("Supported languages").splitlines() if "the accepted values are" in s)
    assert _values_after(sentence, "the accepted values are") == PUBLIC_VALUES


def test_api_language_values_are_public_only():
    row = next(line for line in API.splitlines() if line.startswith("| `language` |"))
    assert _values_after(row, "Project language:") == PUBLIC_VALUES


# ---------- Command-line help ----------

def _check_parser():
    sub = next(a for a in cli.create_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return sub.choices["check"]


def _language_action():
    return next(a for a in _check_parser()._actions if "--language" in a.option_strings)


def test_check_help_names_public_language_values_only():
    """`headrace check --help` (usage line included) names only python, javascript, typescript, go, java, kotlin, rust,
    php, csharp, swift, cpp and r."""
    assert "python, javascript, typescript, go, java, kotlin, rust, php, csharp, swift, cpp, r" in _language_action().help
    hits = other_language_hits({"check --help": _check_parser().format_help()})
    assert not hits, f"check --help lists other language values: {hits}"


def test_every_accepted_language_value_is_public():
    """No language value is left unpublished: the values --language accepts are exactly the public ones."""
    assert ALL_VALUES == set(PUBLIC_VALUES)


def test_check_still_accepts_every_language_value():
    """Behavior is unchanged: --language still accepts every original value."""
    assert set(_language_action().choices) == ALL_VALUES
    for value in sorted(ALL_VALUES):
        assert cli.create_parser().parse_args(["check", ".", "--language", value]).language == value


# ---------- Guards added after review: statements must also hold for projects the code still recognizes, and
# the wording must not hint at other languages ----------

@pytest.mark.parametrize("sample, token", [
    ("the extra installs tree-sitter-c for the headers", "tree-sitter-c"),
    ("the extra installs tree-sitter-c, tree-sitter-go and tree-sitter-php", "tree-sitter-c"),
    ("the sources live in `.c` files", "`.c`"),
    ("the tree-sitter C-language package", "C language"),
    ("a repository with only C headers", "C files"),
    ("a project of C sources", "C files"),
    ("written in plain C", "plain C"),
    ("ANSI C compilers", "plain C"),
    ("the C standard library's shell call", "C library"),
    ("a C-family walker", "C-family"),
], ids=["c-grammar", "c-grammar-in-list", "extension", "hyphenated", "headers", "sources", "plain", "ansi",
        "library", "family"])
def test_variant_spellings_are_caught(sample, token):
    """Spellings with an underscore, a hyphen or inside a path are caught too."""
    assert token in {hit[2] for hit in other_language_hits({"x.md": sample})}


# (document, wording that must not come back): either it does not hold for projects the code still recognizes,
# or it hints at other languages
STALE_PHRASES = [
    ("README.md", "grammar libraries for each language"), ("README.md", "each language's grammar"),
    ("README.md", "multi-language parsing"), ("README.md", "all languages"),
    ("docs/GUIDE.md", "grammar libraries for each language"), ("docs/CHANGELOG.md", "grammar libraries for each language"),
    ("docs/GUIDE.md", "each language's grammar"), ("docs/CHANGELOG.md", "each language's grammar"),
    ("docs/API.md", "always one of the supported languages"),
    ("docs/CHANGELOG.md", "even exponential"),
    ("docs/GUIDE.md", "multi-language parsing"),
    ("docs/CONTRIBUTING.md", "packages for each language"), ("docs/CONTRIBUTING.md", "each language's package"),
    ("docs/TESTING.md", "all language packages"),
    ("docs/GUIDE.md", "all languages"), ("CONFIG.md", "all languages"),
]


@pytest.mark.parametrize("doc, phrase", STALE_PHRASES)
def test_stale_language_phrases_are_gone(doc, phrase):
    assert phrase not in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} still says \"{phrase}\""


def _detection_paragraph():
    return next(p for p in _section("Supported languages").split("\n\n") if p.startswith("Auto-detection"))


def test_python_fallback_claim_is_conditional(tmp_path):
    """The "treated as Python" fallback must be stated as "source files are all Python and there are no project
    marker files": a directory without marker files but with other source files at the root is not necessarily
    detected as Python, so an unconditional statement would be wrong."""
    sentence = next(s for s in re.split(r"(?<=[.;])\s+", _detection_paragraph())
                    if "treated as Python" in s and "marker files" in s)
    assert "source files are all Python" in sentence, sentence
    row = next(line for line in _section("Supported languages").splitlines() if line.startswith("| Python |"))
    assert "a directory whose source files are all Python and that has no project marker files" in row, row
    only_py = tmp_path / "only_py"
    only_py.mkdir()
    (only_py / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert detect_language(only_py, gitignore=None) == "python"
    mixed = tmp_path / "mixed"
    mixed.mkdir()
    (mixed / "a.py").write_text("x = 1\n", encoding="utf-8")
    (mixed / "main.cpp").write_text("int main() {}\n", encoding="utf-8")
    assert detect_language(mixed, gitignore=None) != "python", \
        "without marker files but with other source files at the root the code does not pick Python, so the GUIDE must not be unconditional"


def test_pass_through_claim_is_scoped_to_project_language():
    """The "pass directly" sentence must be limited to files that are not in the project language: extensions
    of the project language are checked."""
    sentence = next(s for s in re.split(r"(?<=\.)\s+", _section("Supported languages")) if "pass directly" in s)
    assert "files that are not in the project language" in sentence, sentence
    assert language_for_path("main.cpp", "python") is None
    assert language_for_path("main.cpp", "cpp") == "cpp"


def test_tree_sitter_size_limit_note_names_the_measured_languages():
    """Above HEADRACE_TREE_SITTER_MAX_KB the regex path is used and it is the function length of the languages
    tree-sitter measures (JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift and C++) that is recorded as 0 (Python never goes through
    tree-sitter); the bullet names them all, not JS/TS alone."""
    bullet = next(line for line in README.splitlines() if line.startswith("- **Regex-based parsing is approximate**"))
    assert ("the function length (lines) of JS/TS, Go, Java, Kotlin, Rust, PHP, C#, Swift, and C++ functions is "
            "likewise recorded as 0" in bullet)
    assert "the JS/TS function length (lines) is likewise recorded as 0" not in bullet
    assert "measured on the worst grammar library" in bullet, \
        "the quadratic timings were measured on the worst grammar library, and the GUIDE should say so"
