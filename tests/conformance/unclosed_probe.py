"""The probe of code whose brackets or quoting do not close (queue row AZL-31; test support): each language's
conformance sample with dangerous calls on and one dangerous call in its subject (R also with the r section on), and
every shape of unreadable line (6 single brackets, 8 combinations, each language's literals and comments) at six
positions (the start, the middle, before the long function, inside it, the last line, before the comment padding);
for Go, Java, Kotlin, Rust and R also a file that ends inside a dangerous call (OPEN_CALLS, ledger row C09-20). A run
gives, per variant, the shape the program reads, the checks whose findings shrink against the clean subject (for the
open call: against the same file with the call closed), and the checks the notes name. core_unclosed.AFFECTED is
measured on it (tests/test_unclosed_probe.py holds it)."""
import collections
import re
from pathlib import Path
from typing import Dict, List, NamedTuple

from conformance.language_samples import RULES, SAMPLES

DANGEROUS = {"javascript": ("eval(code);", None), "typescript": ("eval(code);", None),
             "go": ('exec.Command("sh", "-c", "x")', ('\t"fmt"\n', '\t"fmt"\n\t"os/exec"\n')),
             "java": ('Runtime.getRuntime().exec("ls");', None), "kotlin": ('Runtime.getRuntime().exec("ls")', None),
             "rust": ("libc::system(cmd);", None), "php": ("eval($code);", None),
             "csharp": ("Assembly.LoadFrom(path);", ("using System.Text;\n",
                                                     "using System.Text;\nusing System.Reflection;\n")),
             "swift": ("dlopen(path, 0)", None), "cpp": ("system(cmd);", None), "r": ("attach(df)", None)}
BRACKET_LINES = ["(", ")", "[", "]", "{", "}", "if (a {", "f(x, {", "x = [1, (2", "{ (", ") {", "}}", "))", "]]"]
LITERAL_LINES = {
    "javascript": ['"abc', "'abc", "`abc", "`a ${", "/* abc", "x = ("],
    "go": ['"abc', "`abc", "'a", "/* abc"],
    "java": ['"abc', '"""', "'a", "'ab", "/* abc", "/** abc"],
    "kotlin": ['"abc', '"""abc', '"a ${', "`abc", "'a", "/* abc", "/* /* abc */"],
    "rust": ['"abc', 'r#"abc', 'b"abc', "/* abc", "/* /* abc */"],
    "php": ['"abc', "'abc", "$x = <<<EOT", "$x = <<<'EOT'", '$x = <<<"EOT"', "`abc", '"a {$', "/* abc", "/** abc"],
    "csharp": ['"abc', '"""', '@"abc', '$"a {', '$@"abc', "'a", "/* abc"],
    "swift": ['"abc', '#"abc', '"""', '#"""', '"a \\(', "/* abc", "/* /* abc */"],
    "cpp": ['"abc', 'R"x(abc', 'u8"abc', "'a", "L'a", "/* abc"],
    "r": ['"abc', "'abc", 'r"(abc', "`abc"],
}
LITERAL_LINES["typescript"] = LITERAL_LINES["javascript"]
R_SECTION = """r:
  top_level: [{paths: ["R/**"], max_ratio: 0.0, min_statements: 1}]
  implicit_globals: {enabled: true, severity: warning, nse_functions: []}
  side_effects: [{paths: ["R/**"], scope: anywhere}]
  entry_points: ["run.R"]
"""
# The words of a check's notes, by the type of its findings
CHECK_OF_TYPE = {"naming": "naming", "dependency": "layer dependencies", "size": "function length",
                 "duplication": "duplicate detection", "duplicate_content": "duplicate bodies",
                 "pattern": "forbidden patterns", "test_presence": "test file check",
                 "script_structure": "script structure", "implicit_global": "implicit globals",
                 "side_effect": "side effects"}
UNCLOSED_WORDS = ("do not close", "does not close")
# A file that ends inside a dangerous call whose reader reads the call's arguments to find it (ledger row C09-20;
# design K3, line R4): the call's head, its last line closed (the twin) and that line left open (open_call). The file
# is cut at the call, which stands inside a function (Java: a method of a class), so the first bracket left open is
# the enclosing function's (the class's) brace and the call's lines follow it: the note is not withheld for want of
# code after its line (an open call on the last line of a file, with no bracket open before it, is: see
# tests/test_unclosed_open_call.py, the cases that wait for the design). One row per language
# whose reader finds such a call only through checkers.dangerous_calls.common._go_arguments (None when the call does
# not close): Go (exec.Command), Java and Kotlin (ProcessBuilder), Rust (Command::new(...).arg) and R (system). Not
# here: PHP reads arguments only to leave a call out (an open call is still found), JavaScript and TypeScript find a
# call by its head, and C#, Swift and C++ already name forbidden patterns in their bracket cells
OPEN_CALLS = {"go": ('exec.Command("sh", "-c",', '\t"x")', '\t"x"'),
              "java": ('new ProcessBuilder("sh", "-c",', '    "x");', '    "x"'),
              "kotlin": ('ProcessBuilder("sh", "-c",', '    "x")', '    "x"'),
              "rust": ('std::process::Command::new("sh").arg(', '    "-c");', '    "-c"'),
              "r": ("system(value,", "  intern = TRUE)", "  intern = TRUE")}


class Run(NamedTuple):
    language: str
    variant: str
    line: str
    position: str
    shape: str
    lost: frozenset
    noted: frozenset
    notes: tuple


def with_dangerous_call(code: str, language: str) -> str:
    call, imported = DANGEROUS[language]
    if imported:
        code = code.replace(imported[0], imported[1], 1)
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if "FORBIDDEN_MARKER" in text)
    indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
    return "\n".join(lines[:at] + [indent + call] + lines[at:])


def open_call(code: str, language: str, closed: bool) -> str:
    """The subject cut at its dangerous call, which is replaced by the language's call of OPEN_CALLS, closed or left
    open: the file ends inside that call"""
    head, closing, left_open = OPEN_CALLS[language]
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if DANGEROUS[language][0] in text)
    indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
    return "\n".join(lines[:at] + [indent + head, indent + (closing if closed else left_open)]) + "\n"


def closed_call(code: str, language: str) -> str:
    """The subject whose dangerous call is replaced by the language's call of OPEN_CALLS, closed, and whose every
    bracket closes: the twin of open_call that holds the same call in a file that closes"""
    head, closing, _ = OPEN_CALLS[language]
    lines = code.split("\n")
    at = next(i for i, text in enumerate(lines) if DANGEROUS[language][0] in text)
    indent = lines[at][:len(lines[at]) - len(lines[at].lstrip())]
    return "\n".join(lines[:at] + [indent + head, indent + closing] + lines[at + 1:])


def positions(code: str, language: str) -> Dict[str, int]:
    lines = code.split("\n")
    long_at = next(i for i, t in enumerate(lines) if "unction" in t and ("Bad" in t or "bad_" in t or "BAD" in t))
    padding = next(i for i, t in enumerate(lines) if t.lstrip().startswith(("//", "#")) and " line 0" in t)
    return {"start": 1 if language == "php" else 0, "middle": len(lines) // 2, "before": long_at,
            "inside": long_at + 1, "last": len(lines) - 1, "before_padding": padding}


def project(root: Path, language: str, r_section: bool = False):
    """The sample project of language under root: (subject path, subject code)"""
    sample = SAMPLES[language]
    rel = sample["subject"]
    code = with_dangerous_call(sample["files"][rel], language)
    if r_section:  # a side effect in the long function, for the r section's check of side effects
        code = code.replace("  attach(df)\n", "  attach(df)\n  write.csv(value, \"out.csv\")\n", 1)
    rules = RULES.format(language=language, views=sample["views"], repositories=sample["repositories"])
    rules = rules.replace("forbidden_patterns:\n", "forbidden_patterns:\n  dangerous_calls: true\n")
    files = {**sample["files"], rel: code, ".headrace/rules.yaml": rules + (R_SECTION if r_section else "")}
    for path, text in files.items():
        full = root / path
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(text, encoding="utf-8")
    return rel, code


def _shrunk(clean, broken) -> frozenset:
    def bag(result):
        return collections.Counter((v.type, re.sub(r"\d+", "#", str(v.message))) for v in result.violations)
    before, after = bag(clean), bag(broken)
    return frozenset(CHECK_OF_TYPE.get(t, t) for (t, m), n in before.items() if after[(t, m)] < n)


def _run(language: str, variant: str, line: str, position: str, rel: str, clean, broken: str, result) -> Run:
    """The run of one variant: broken, checked as result, against clean, the result of the code it was made from"""
    from headrace.source_closure import unclosed_structure
    notes = tuple(str(n) for n in result.skipped_checks if any(w in str(n) for w in UNCLOSED_WORDS))
    shape = unclosed_structure(broken, language, rel)
    return Run(language, variant, line, position, shape.shape if shape else "", _shrunk(clean, result),
               frozenset(n.split(" for ")[0] for n in notes), tuple(str(n) for n in result.skipped_checks))


def runs(make_dir, only=None) -> List[Run]:
    """Every variant of every language (make_dir(name) gives a fresh directory); a language of OPEN_CALLS also with
    its call left open at the end of the file, against the same file with the call closed (position "end")"""
    from headrace import Headrace
    found = []
    for language in (only or LITERAL_LINES):
        for variant in (["plain", "rsection"] if language == "r" else ["plain"]):
            root = make_dir(f"{language}-{variant}")
            rel, code = project(root, language, variant == "rsection")
            guard = Headrace(str(root))
            clean = guard.check_new_code(rel, code)
            lines = code.split("\n")
            for line in BRACKET_LINES + LITERAL_LINES[language]:
                for position, at in positions(code, language).items():
                    broken = "\n".join(lines[:at] + [line] + lines[at:])
                    found.append(_run(language, variant, line, position, rel, clean, broken,
                                      guard.check_new_code(rel, broken)))
            if language in OPEN_CALLS:
                broken = open_call(code, language, closed=False)
                found.append(_run(language, variant, OPEN_CALLS[language][0], "end", rel,
                                  guard.check_new_code(rel, open_call(code, language, closed=True)), broken,
                                  guard.check_new_code(rel, broken)))
    return found
