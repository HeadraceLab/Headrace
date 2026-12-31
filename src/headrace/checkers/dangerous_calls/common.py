"""What the dangerous-call families of the forbidden-pattern checker share: the one table of which program and flag run a
shell command (shell_command), the shells and shell flags of Go, JVM and Rust, the bracket spans and call arguments
read on masked source, the brace pattern, the dynamic-code suggestion, and the blanking and merging of spans. Split
out of checkers/patterns.py unchanged, but for shell_command (design K10, Line 0); checkers/patterns re-exports every
name it moved."""

import re
from typing import Dict, List, Optional, Sequence, Tuple


# The shells and shell flags the Go, JVM and Rust calls look for, and their suggestion
_GO_SHELLS = frozenset({"sh", "bash", "zsh", "/bin/sh", "/bin/bash", "cmd", "cmd.exe", "powershell"})
_GO_SHELL_FLAGS = frozenset({"-c", "/C", "/c"})
_GO_SHELL_SUGGESTION = "pass the program and its arguments directly"
_GO_BRACKETS = re.compile(r"[()\[\]{},]")
_RUST_BRACES = re.compile(r"[{}]")
_PHP_EVAL_SUGGESTION = "remove the dynamic code; use a data format or a dispatch table"


def _go_bracket_spans(masked: str) -> Dict[int, Tuple[int, List[int]]]:
    """Every bracket of the masked Go source in one pass: opening offset -> (closing offset, offsets of the commas at its
    own level). An opening bracket that never closes is left out, and a closing bracket closes the innermost open one
    whatever its kind, so the pass is linear on any input."""
    spans: Dict[int, Tuple[int, List[int]]] = {}
    stack: List[Tuple[int, List[int]]] = []
    for match in _GO_BRACKETS.finditer(masked):
        char, pos = match.group(), match.start()
        if char in "([{":
            stack.append((pos, []))
        elif char == ",":
            if stack:
                stack[-1][1].append(pos)
        elif stack:
            opening, commas = stack.pop()
            spans[opening] = (pos, commas)
    return spans


def _go_arguments(code: str, spans: Dict[int, Tuple[int, List[int]]], opening: int) -> Optional[List[str]]:
    """The arguments of the call whose ( is at opening, as source text split at the call's own commas (so commas inside
    strings and nested calls do not split); None when the call does not close"""
    if opening not in spans:
        return None
    closing, commas = spans[opening]
    bounds = [opening] + commas + [closing]
    parts = (code[a + 1:b].strip() for a, b in zip(bounds, bounds[1:]))
    return [part for part in parts if part]


def _blank_spans(code: str, spans: List[Tuple[int, int]]) -> str:
    """The code with each (start, end) span (a comment) replaced by spaces, line breaks kept, offsets unchanged: the
    arguments of a C# call are read without the comments between them"""
    if not spans:
        return code
    parts, position = [], 0
    for start, end in spans:
        parts.append(code[position:start])
        parts.append(re.sub(r"[^\n]", " ", code[start:end]))
        position = end
    parts.append(code[position:])
    return "".join(parts)


def _merged(spans: List[Tuple[int, int]]) -> List[Tuple[int, int]]:
    merged: List[Tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


# ---------- Which program and flag run a shell command: the one table (design K10, section 2, fact 1) ----------
#
# The rule, and its limits (the lead's addendum of 2026-12-22, question 4: one table for every family, which says what
# it holds and what it does not). A family hands the program and the arguments after the program's own name (an exec
# call's argv[0] is not among them), as the literal texts its own literal reader read (escapes decoded by that reader;
# None for an argument that is no literal). The program is judged by its name after its directory (/ or \) and a
# trailing .exe (in any case):
# - a POSIX shell (_POSIX_SHELLS, the name in its own case) runs text with an option cluster holding c (-c, -lc, -ec)
#   among the options before its first operand: -o, +o, -O and +O, --rcfile and --init-file take the next argument as their
#   value, -- and - end the options, an argument that is no literal is passed over, and the first operand (a script)
#   ends the search, since what follows it is the script's;
# - env (/usr/bin/env) starts the program after its options and NAME=value assignments (-u, -C, -P, --unset and --chdir
#   take the next argument as their value; -S and --split-string split their string at blanks into the program and its
#   first arguments; a long option written with its value after = is one argument): that program is
#   judged by this same rule;
# - cmd (any case) runs text with /c or /k (any case, alone or glued to its text) after other /x switches; an operand
#   before them ends the search;
# - PowerShell (powershell, pwsh; any case) runs text with a parameter that is any prefix of -Command or of
#   -EncodedCommand (or -ec, -cwa), in any letter case (-Command is read first: -c and -co are -Command, -e is
#   -EncodedCommand); -File (any prefix of it) runs a script; a parameter that takes a value takes the next argument;
#   and a first argument that is no parameter is run as a command by powershell (Windows PowerShell) and as a script
#   file by pwsh (PowerShell 6 and later).
# What the table does NOT hold, said as its limits: a program started through another one than env (sudo, nice,
# xargs, busybox sh); a shell outside _POSIX_SHELLS, cmd and PowerShell (fish, nu, an interpreter's -c such as
# python -c); a PowerShell parameter written with / instead of - (read as a first argument that is no parameter: a
# command for powershell, a script file for pwsh), or with its value after a colon (-Command:x); env -S glued to its
# string (-Sbash); any other valued option of a shell or of env written apart from its value; and a command line given as ONE text (CreateProcess's, cmd's "/c dir" in one
# argument), which a family splits into words before it asks.
_POSIX_SHELLS = frozenset({"sh", "bash", "zsh", "dash", "ksh", "ash", "mksh", "csh", "tcsh"})
_POSIX_VALUED = frozenset({"--rcfile", "--init-file"})
_ENV = "env"
_ENV_VALUED = frozenset({"-u", "-C", "-P", "--unset", "--chdir"})
_ENV_SPLIT = frozenset({"-S", "--split-string"})
_CMD = "cmd"
# Windows PowerShell runs a first argument that is no parameter as a command; PowerShell 6 and later as a script file
_POWERSHELL_POSITIONAL_RUNS = {"powershell": True, "pwsh": False}
# The parameters whose prefixes run text, read first; then -File; then those that take a value. A prefix is read as
# the first of these it begins (so -c is -Command and -e is -EncodedCommand), the documented aliases as written
_POWERSHELL_RUNS = ("command", "encodedcommand", "commandwithargs")
_POWERSHELL_RUNS_ALIASES = frozenset({"ec", "cwa"})
_POWERSHELL_FILE = "file"
_POWERSHELL_VALUED = ("configurationname", "configurationfile", "custompipename", "executionpolicy", "inputformat",
                      "outputformat", "psconsolefile", "settingsfile", "version", "windowstyle", "workingdirectory")
_POWERSHELL_VALUED_ALIASES = frozenset({"config", "settings", "ep", "if", "of", "wd", "inp"})
# The switches, whose prefixes are not read as a parameter that takes a value (-i is -Interactive, not -InputFormat)
_POWERSHELL_SWITCHES = ("help", "interactive", "login", "mta", "noexit", "nologo", "noninteractive", "noprofile",
                        "noprofileloadtime", "sshservermode", "sta")
_ASCII_LETTERS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")


def _option_letters(argument: str) -> str:
    """The letters of an option cluster (-lc, +o): the characters after a leading - or +, when they are one or more
    ASCII letters and nothing else; "" for any other argument. One pass over the argument, each character read once
    (C++'s _CPP_SHELL_COMMAND_FLAG is this rule with - and a c among the letters)"""
    if len(argument) < 2 or argument[0] not in "-+":
        return ""
    for index in range(1, len(argument)):
        if argument[index] not in _ASCII_LETTERS:
            return ""
    return argument[1:]


def _program_name(program: str) -> str:
    """The name of a program after its directory (/ or \\) and a trailing .exe in any case"""
    name = program[max(program.rfind("/"), program.rfind("\\")) + 1:]
    return name[:-4] if name[-4:].lower() == ".exe" else name


def _posix_runs_text(arguments: Sequence[Optional[str]], start: int) -> bool:
    valued = False
    for index in range(start, len(arguments)):
        argument = arguments[index]
        if valued or argument is None:
            valued = False
            continue
        if argument in ("--", "-"):
            return False
        if argument.startswith("--"):
            valued = argument in _POSIX_VALUED
            continue
        letters = _option_letters(argument)
        if letters:
            if argument[0] == "-" and "c" in letters:
                return True
            valued = "o" in letters or "O" in letters  # -o pipefail, and bash's -O extglob
            continue
        if not argument.startswith("-"):
            return False  # the first operand: a script, whose arguments follow it
    return False


def _cmd_runs_text(arguments: Sequence[Optional[str]], start: int) -> bool:
    for index in range(start, len(arguments)):
        argument = arguments[index]
        if argument is None:
            continue
        if not argument.startswith("/"):
            return False
        if argument[1:2].lower() in ("c", "k"):
            return True
    return False


def _powershell_parameter(name: str) -> str:
    """What the PowerShell parameter name (lower case, without its -) does: "runs", "file", "valued" or "switch"
    (a parameter the table does not know is read as a switch)"""
    if name in _POWERSHELL_RUNS_ALIASES or any(full.startswith(name) for full in _POWERSHELL_RUNS):
        return "runs"
    if _POWERSHELL_FILE.startswith(name):
        return "file"
    if name in _POWERSHELL_VALUED_ALIASES or (any(full.startswith(name) for full in _POWERSHELL_VALUED)
                                              and not any(full.startswith(name) for full in _POWERSHELL_SWITCHES)):
        return "valued"
    return "switch"


def _powershell_runs_text(name: str, arguments: Sequence[Optional[str]], start: int) -> bool:
    valued = False
    for index in range(start, len(arguments)):
        argument = arguments[index]
        if valued or argument is None:
            valued = False
            continue
        if len(argument) < 2 or argument[0] != "-":
            return _POWERSHELL_POSITIONAL_RUNS[name]
        does = _powershell_parameter(argument[1:].lower())
        if does in ("runs", "file"):
            return does == "runs"
        valued = does == "valued"
    return False


def shell_command(program: Optional[str], arguments: Sequence[Optional[str]]) -> bool:
    """Whether the program, started with the arguments after its own name, runs text as a shell command: the one
    table every dangerous-call family asks (the rule and its limits are written above _POSIX_SHELLS). program and each
    argument are literal texts, None where the family's reader found no literal"""
    position = 0
    while program:
        name = _program_name(program)
        folded = name.lower()
        if name in _POSIX_SHELLS:
            return _posix_runs_text(arguments, position)
        if folded == _CMD:
            return _cmd_runs_text(arguments, position)
        if folded in _POWERSHELL_POSITIONAL_RUNS:
            return _powershell_runs_text(folded, arguments, position)
        if name != _ENV:
            return False
        program = None
        while position < len(arguments):  # env: its options and assignments, then the program it starts
            argument = arguments[position]
            position += 1
            if argument is None:
                return False
            if argument in _ENV_SPLIT and position < len(arguments) and arguments[position] is not None:
                words = arguments[position].split()
                arguments, position = words + list(arguments[position + 1:]), 0
                continue
            if argument in _ENV_VALUED:
                position += 1
            elif not argument.startswith("-") and "=" not in argument:
                program = argument
                break
    return False
