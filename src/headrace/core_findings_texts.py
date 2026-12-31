"""
Core findings texts - what explain_violation says of each kind of finding (the table of kinds, core_findings): its
description and its common fixes, in the order explain_violation names the types ("known types: ...")

Every kind of the table has an entry (tests/test_core_findings.py). The parse_error fixes quote the reason prefixes
through the constants that produce them, so the two cannot drift apart.
"""
from typing import Dict

from .checkers.base import NESTED_TOO_DEEP, TOO_COMPLEX
from .checkers.size import CLASS_LIMIT_SUGGESTION, FILE_LIMIT_SUGGESTION, FUNCTION_LIMIT_SUGGESTION
from .utils import NO_PARSE_THREAD_PREFIX, PARSE_THREAD_DIED_PREFIX, SOURCE_TOO_LARGE_PREFIX
from .visible import with_article

# The fix for a class over its methods limit; explain_violation gives it with the keyword of the finding it explains in
# place of class (tools.explain_tools.class_like_fix, the designer's answer 11b)
CLASS_FIX_WORDS = "for {named} with more methods than max_class_methods, {suggestion}"
CLASS_FIX = CLASS_FIX_WORDS.format(named=with_article("class"), suggestion=CLASS_LIMIT_SUGGESTION)

# The neutral sharing fix of a duplicate name, which explain_violation replaces by the advice of the language of the
# files the message names (tools/explain_tools.duplication_sharing_fix, wo-21)
NEUTRAL_SHARING_FIX = "share the code through composition, or through inheritance where the language has it"

EXPLANATIONS: Dict[str, Dict] = {
    "naming": {
        "description": ("naming checks keep the code style consistent and readable; in R, a file name with an "
                        "execution-order prefix (02_clean.R) under the paths of r.numbered_files is an info-level "
                        "naming finding; overrides gives the files a glob matches their own naming styles (the "
                        "first matching entry that sets a naming key applies), and a naming violation whose style such "
                        "an entry sets names its pattern"),
        "common_fixes": [
            "name functions and variables in snake_case",
            "name classes in PascalCase",
            "name constants in UPPER_SNAKE_CASE",
            "for a numbered R file, let an entry point or a pipeline order the steps instead of numbered file "
            "names",
        ],
    },
    "dependency": {
        "description": ("dependency direction checks keep the layers from becoming coupled to each other: a layer "
                        "must not import the layers in its forbidden_dependencies, and the forbidden_packages of "
                        "a layer, or of the rules file for every file, name external packages that must not be "
                        "imported (a message such as \"layer 'views' must not import the package 'sqlalchemy'\"); "
                        "an entry of a layer's allowed_dependencies lets one of its files depend on one forbidden "
                        "layer, with a reason"),
        "common_fixes": [
            "decouple modules through interfaces",
            "use dependency injection",
            "follow the layered architecture",
            "for a forbidden package, move the code that uses the package into the layer the suggestion names, "
            "or into one of the layers it lists",
            "for a package no file may import, remove the import or replace the package with one the rules allow",
            "for one file that must keep a forbidden dependency for now, allow it in its layer's allowed_dependencies "
            "with from (the file), to (the layer) and a reason",
        ],
    },
    "size": {
        "description": ("size checks keep files, classes, and functions at a maintainable size; a function that "
                        "defines nested functions is a container: max_function_lines and warn_function_lines apply "
                        "to its own lines (its lines minus the lines its nested functions cover) at the level of "
                        "size.severity, and a container longer than max_function_lines in all also gets a note at "
                        "the level of size.container_severity; a file or function above a soft threshold "
                        "(size.warn_file_lines, size.warn_function_lines) but within its limit is an info-level "
                        "notice; size.max_nesting, when set, limits how deeply the conditionals, loops, switches, "
                        "tries, resource blocks and closures with a block body of a function are nested, and a "
                        "deeper function is a size violation at the level of size.severity (the kind nesting); "
                        "overrides gives the files a glob matches their own limits (the first matching "
                        "entry that sets a size key applies), and a size violation under an override names its "
                        "pattern"),
        "common_fixes": [
            f"for a function longer than max_function_lines, {FUNCTION_LIMIT_SUGGESTION}",
            CLASS_FIX,
            f"for a file longer than max_file_lines, {FILE_LIMIT_SUGGESTION}",
            f"for a container function whose own lines exceed max_function_lines, {FUNCTION_LIMIT_SUGGESTION}",
            f"for a container function, {FUNCTION_LIMIT_SUGGESTION}",
            "for a function nested deeper than size.max_nesting, return early, or move the inner block into a "
            "function of its own",
            "for files that are long by nature, such as tests, give them their own limits with overrides",
        ],
    },
    "duplication": {
        "description": "duplicate code checks reduce redundant implementations",
        "common_fixes": [
            "extract shared functions",
            NEUTRAL_SHARING_FIX,
            "extract utility functions",
        ],
    },
    "duplicate_content": {
        "description": ("the duplicate body check found a function with the same body as another function once "
                        "comments, docstrings and literals are set aside and local names are renumbered "
                        "(duplication.content); at the default level info the finding carries 0 points toward the "
                        "risk score, so it never changes the verdict"),
        "common_fixes": [
            "extract the shared body into one function and call it from each place",
            "when the copies are intended (generated code kept in the tree, a platform variant), add the name to "
            "duplication.content.ignore",
            "raise duplication.content.min_lines or duplication.content.min_tokens to leave short functions out",
            "set duplication.content.severity to warning or error to let the findings count toward the risk score",
        ],
    },
    "test_presence": {
        "description": ("the test-file check looks for a test file of each source file: by file name (such as "
                        "test_<stem>.py, <stem>.test.ts, or <stem>_test.go next to the file or in a test "
                        "directory), or by the patterns of test_presence.patterns where the project gives them "
                        "(a pattern can name the file's directory); it measures no coverage and runs no tests, "
                        "so a test file that neither the names nor the patterns describe is not found"),
        "common_fixes": [
            "add a test file under a name the check looks for (CONFIG.md, section 6)",
            "when the project names or places its test files another way, describe its convention with "
            "test_presence.patterns",
            "for directories where no test file is expected, add an exemption with checks: [test_presence], or "
            "turn the check off with test_presence.enabled: false",
        ],
    },
    "pattern": {
        "description": ("forbidden pattern checks find code the rules file forbids: the built-in dangerous calls "
                        "(forbidden_patterns.dangerous_calls) and the project's own patterns "
                        "(forbidden_patterns.custom)"),
        "common_fixes": [
            "follow the suggestion of the violation, which names a safer form of the call",
            "run commands with subprocess.run (Python) or execFile and spawn (JS/TS) and a list of arguments",
            "parse data with json or yaml.safe_load instead of evaluating or unpickling it",
            "for a custom pattern, remove or replace the matching code as the pattern's message says",
        ],
    },
    "unused_import": {
        "description": ("unused import checks find names a Python module imports and never references, which "
                        "keep dependencies around that the code no longer needs"),
        "common_fixes": [
            "remove the import when the module no longer needs it",
            "use the imported name where the code was meant to use it",
            "list a name the module re-exports in __all__, or re-export it with import x as x",
            "import an optional dependency inside try/except ImportError",
            "mark an import kept on purpose with # noqa: F401",
            "turn the check on or off with unused_imports.enabled (off by default) and set its level with "
            "unused_imports.severity",
        ],
    },
    "script_structure": {
        "description": ("the structure checks of the r section (each off until the rules file or a template turns "
                        "it on) found R code outside the chosen structure: top-level statements outside function "
                        "definitions above an r.top_level ratio, a statement in _targets.R that is no target "
                        "definition or an assignment in _targets.R that reads data when the file runs "
                        "(r.targets_file), or an unmet project "
                        "requirement: no renv.lock at the root, a directory .gitignore does not ignore "
                        "(r.require), a source() call outside the entry points, or an entry point of "
                        "r.entry_points that does not exist"),
        "common_fixes": [
            "move top-level code into functions and call them from the entry point or from a target",
            "keep _targets.R to library(), tar_source(), tar_option_set() and the list of targets",
            "read the data in a target (tar_target()) instead of at the top of _targets.R",
            "record the package versions with renv::init() and renv::snapshot()",
            "add the directory of generated outputs to .gitignore",
            "call functions instead of source() outside the entry points",
            "create the entry point r.entry_points names, or correct its path",
        ],
    },
    "implicit_global": {
        "description": ("the implicit global check (r.implicit_globals) found an R script that uses a name "
                        "another script of the project defines or saves, which it does not source, so it works "
                        "only when that script ran first, that reads a global a file it sources creates, or "
                        "that an entry file (r.entry_points, _targets.R, a standalone Shiny application) sources "
                        "this file before the file that defines or writes the name"),
        "common_fixes": [
            "source() the file that defines the name, or pass the value as an argument",
            "turn the shared code into a function under R/ and call it",
            "save and load the object with saveRDS() and readRDS() under literal paths",
            "name a data-masking function of the project in r.implicit_globals.nse_functions",
            "source the defining file earlier in the entry file, or use the name inside a function",
        ],
    },
    "side_effect": {
        "description": ("the side-effect check (r.side_effects) found a call that writes a file, opens or closes "
                        "a graphics device, or changes the session in R code that the rules keep free of side "
                        "effects, or a write into a directory r.read_only lists, which is an error"),
        "common_fixes": [
            "return values from the functions under R/ and do the I/O in the entry point or in a target",
            "for a targets file target, return the written path from the function (r.file_targets)",
            "write outputs elsewhere (output/) and keep read-only data as it was delivered",
            "set the calls an entry of r.side_effects reports with its calls key",
        ],
    },
    "artifact_placement": {
        "description": ("the artifact check (r.artifacts) found a data or output file (.rds, .RData, .csv, .png "
                        "and the other artifact suffixes) outside every directory r.artifacts.allowed names, which "
                        "the repository's .gitignore files do not ignore"),
        "common_fixes": [
            "write it into an allowed directory",
            "ignore it in .gitignore",
            "add its directory to r.artifacts.allowed",
        ],
    },
    "dependency_cycle": {
        "description": ("writing this code would make files depend on each other in a circle that the project "
                        "does not have in its last scan (dependency_cycles); it is reported when code is about to "
                        "be written, before the cycle exists, and when a commit or the changes since a revision are "
                        "checked (pre-commit, the pre-commit hook, check --base), against the revision before them, "
                        "because a cycle once written is hard to take apart and every later change to one of its "
                        "files can reach all the others. The project's existing cycles are no finding "
                        "(visualize_cycles and suggest_refactoring show them), and a file of an existing group may "
                        "import another file of its group; a forced write (safe_write with force) is not checked for "
                        "new cycles. A check of a commit, or of the changes since a revision, that did not run "
                        "(a git call failed), or that did not run for a changed file the scan cannot read, is "
                        "this finding too: its message says why and what to do, and "
                        "dependency_cycles.commits: false switches that check off. So is a cycle of a commit of which it "
                        "cannot be determined whether it is new, because the scan cannot read a file as it was before, or a "
                        "merge conflict stands in it there (but a cycle of layers that hangs on an include of a C++ header that "
                        "could not be read, and a cycle that the imports of both sides of such a conflict make old, which a "
                        "commit passes with a line and check --base refuses); code about to be written is not refused for that, and a line of "
                        "skipped_checks says it"),
        "common_fixes": [
            "move what both files need into a third file that both import, and import neither from the other",
            "turn one of the dependencies round: let the lower-level file accept what it needs as a parameter "
            "or an interface instead of importing the higher-level file",
            "for a project that accepts the cycle, exempt the file with an exemptions entry whose checks name "
            "dependency_cycle, or lower dependency_cycles.severity (or set dependency_cycles.enabled: false)",
            "for a check that did not run, whose level no setting lowers: do what its message says (run it again "
            "where a call of git failed, mend the file the scan cannot read), or switch it off for commits "
            "(dependency_cycles.commits: false)",
            "for a cycle of which it cannot be determined whether it is new, at a level no setting lowers either: if it is "
            "old, switch the check off for that commit (dependency_cycles.commits: false) or compare with a revision in "
            "which the file can be read and holds no merge conflict; if it is new, break it",
        ],
    },
    "second_opinion": {
        "description": ("a finding of the project's second opinion (second_opinion in the rules file): a program "
                        "the rules name, outside Headrace, was asked about the file after the built-in checks, and "
                        "this is what it reported; source names it. It counts as any finding (error 30 points, "
                        "warning 10, info 5), and a baseline never takes it as known. The result's "
                        "second_opinion.decides says whether the verdict depends on such findings. With "
                        "second_opinion.required: true, Headrace itself makes one error-level finding of this type "
                        "for a file whose opinion was not given, with the reason"),
        "common_fixes": [
            "change the code as the message says; the finding is the second opinion's, not a built-in check's",
            "when the opinion is required and was not given, do what the finding's suggestion says: a person "
            "enables external commands for the project on the host, repairs the command, or sets "
            "second_opinion.required: false",
            "for a file the second opinion should not be asked about, narrow second_opinion.files, or exempt the "
            "file with an exemptions entry whose checks name second_opinion, with a reason",
        ],
    },
    "parse_error": {
        "description": ("the code cannot be parsed (syntax error, wrong encoding declaration, or code too complex), "
                        "so the naming, dependency, duplication, and other checks cannot run; it is treated as "
                        "error level and does not pass. At a commit a changed file whose code holds a whole merge "
                        "conflict has one too, beside the findings of the other checks; so has, with check --base, such "
                        "a file that differs from the revision"),
        "common_fixes": [
            "fix the syntax error at the line number given in the message",
            "when a whole merge conflict stands in the file, resolve it and stage the file; a sound file that shows "
            "such lines can be left out of every check with enforcement.ignore_patterns",
            "make sure the encoding declaration matches the file's actual encoding, or remove the wrong "
            "encoding declaration",
            "make sure the code is valid for the Python version of the current interpreter",
            f"when the reason is a name in an import statement with more than 256 segments ({TOO_COMPLEX}), "
            "shorten the name; real code never contains such names",
            f"when the reason is a name in an import statement whose worst-case estimated memory is not below the "
            f"built-in budget ({TOO_COMPLEX}, rejected outright without a trial parse): "
            "for a single name at or above 1 MB, the name is abnormally long and real code is never like this, "
            "so shorten the name; for a whole-file total at or above 16 MB, spread these imports over several "
            "files; in both cases you can exempt the file with enforcement.ignore_patterns; the budget is fixed, "
            "so raising the limits does not help",
            f"when the reason is nesting too deep ({TOO_COMPLEX}: {NESTED_TOO_DEEP}; RecursionError; or Parser "
            "stack overflowed), split up the deeply nested expression or statement; this is a definitive "
            "result, so raising the limits does not help",
            f"when the reason is a trial parse that timed out, exceeded its memory limit, or whose subprocess "
            f"ended abnormally ({TOO_COMPLEX}), you can raise HEADRACE_PARSE_TIMEOUT (seconds) or "
            "HEADRACE_PARSE_MEMORY_MB if the code is genuinely normal",
            "when the reason is a MemoryError without a message (the interpreter ran out of memory while this "
            "process parsed directly, which the two limits above do not cover; before 3.12 the parser's own "
            "nesting limit is reported the same way, so nesting too deep cannot be told apart from running out "
            "of memory): split up the deeply nested expression or statement, and split the file into smaller "
            "ones if the code is genuinely normal; Python 3.12 and later can tell the two cases apart",
            f'when the reason starts with "{SOURCE_TOO_LARGE_PREFIX}" (source over the size limit) or '
            f'"{NO_PARSE_THREAD_PREFIX}" on Python 3.10, split the file into smaller ones, '
            "or switch to a Python 3.11 or later interpreter (which has no such limit)",
            f'when the reason starts with "{PARSE_THREAD_DIED_PREFIX}" (Python 3.10), check again '
            "(the next check recreates the thread); if it keeps happening, switch to a Python 3.11 or later "
            "interpreter",
            "generated files (large data tables, resource files, and so on) can be exempted with "
            "enforcement.ignore_patterns, and every entry point then skips checking them",
        ],
    },
    "path": {
        "description": ("invalid target path: empty, absolute, outside the project directory, a directory, or a "
                        "parent path that cannot be written to; the code cannot be written to this location, so "
                        "it is treated as error level and does not pass"),
        "common_fixes": [
            "use a file path relative to the project root",
            "do not use .. or symlinks to point outside the project directory",
            "make sure the path points to a file rather than a directory, and that no parent path is an "
            "existing file",
        ],
    },
    "file": {
        "description": ("the file to check does not exist, is not a regular file, or cannot be read; no check was "
                        "performed, so it is treated as error level and does not pass"),
        "common_fixes": [
            "make sure the file path is correct and the file exists",
            "make sure the file is readable (permissions, encoding)",
            "when checking the contents of the Git staging area, run inside the repository and stage the file "
            "with git add",
        ],
    },
    "rules_file": {
        "description": ("a file of the project's rules exists and cannot be loaded as a whole: the rules file "
                        "(.headrace/rules.yaml, or the file --config or HEADRACE_CONFIG names), a family's rules file "
                        "(rules.<family>.yaml) or the enforcement file (.headrace/enforcement.json); no permission to read "
                        "it, a symbolic link that leads nowhere or to itself, not a regular file, not UTF-8, not valid "
                        "YAML or JSON, not a mapping, or too large; the project's own rules are unknown, so no file "
                        "passes (for a family's rules file, no file of that family) until a person repairs the file "
                        "(an agent's tools cannot write it); every check result it reaches carries this error, worth "
                        "100 points, which no baseline takes and no exemption covers"),
        "common_fixes": [
            "run headrace rules check, which names what is wrong with the file, and repair the file by hand",
            "give the file read permission, or make a symbolic link lead to the file it stands for",
            "correct the YAML or JSON so that the top level is a mapping, and keep the file under 1 MB",
        ],
    },
}
