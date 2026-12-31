"""The program and argument pairs that run, or do not run, a shell command, and the one verdict of each (design K10,
"the rule-3 test without a file every line edits"; the lead's addendum of 2026-12-22 on question 4: PowerShell is a
shell in every family, and the table says what it holds and what it does not).

Each pair is (program, arguments, verdict, why). The program and the arguments are the literal texts a family's own
literal reader read (escapes decoded by it); None stands for an argument that is no literal. The arguments are those
after the program's own name: an exec call's argv[0] is not among them. tests/test_shell_command.py judges every pair
through checkers.dangerous_calls.common.shell_command; each family that asks the table later adds its own file that
judges every pair through that family (tests/test_shell_command_<family>.py).
"""

RUNS, DOES_NOT = True, False

PAIRS = (
    # The POSIX shells, by the name after the directory
    ("sh", ["-c", "x"], RUNS, "a shell with -c"),
    ("bash", ["-c", "x"], RUNS, "a shell with -c"),
    ("/bin/sh", ["-c", "x"], RUNS, "a directory before the name"),
    ("/usr/bin/bash", ["-c", "x"], RUNS, "any directory before the name (C09-5)"),
    ("/usr/local/bin/zsh", ["-c", "x"], RUNS, "any directory before the name"),
    ("dash", ["-c", "x"], RUNS, "a POSIX shell"),
    ("ksh", ["-c", "x"], RUNS, "a POSIX shell"),
    ("C" + ":\\Program Files\\Git\\bin\\bash.exe", ["-c", "x"], RUNS, "a Windows directory and .exe"),
    ("sh.EXE", ["-c", "x"], RUNS, ".exe in any case"),
    # The flag that runs text: a letter cluster holding c, among the options before the first operand
    ("bash", ["-lc", "x"], RUNS, "a cluster holding c (C09-5)"),
    ("sh", ["-ec", "x"], RUNS, "a cluster holding c"),
    ("sh", ["-xc", "x"], RUNS, "a cluster holding c"),
    ("bash", ["-l", "-c", "x"], RUNS, "c after another option"),
    ("bash", ["--login", "-c", "x"], RUNS, "c after a long option"),
    ("bash", ["-o", "pipefail", "-c", "x"], RUNS, "-o takes the next argument as its value"),
    ("bash", ["+e", "-c", "x"], RUNS, "a + option before -c"),
    ("bash", ["--rcfile", "/etc/x", "-c", "x"], RUNS, "--rcfile takes the next argument as its value"),
    ("sh", [None, "-c", "x"], RUNS, "an argument that is no literal is passed over"),
    ("bash", ["-O", "extglob", "-c", "x"], RUNS, "-O takes the next argument as its value (k10l0-5)"),
    ("bash", ["+O", "extglob", "-c", "x"], RUNS, "+O takes the next argument as its value"),
    ("sh", ["-c"], RUNS, "the flag alone"),
    ("bash", ["script.sh", "-c", "x"], DOES_NOT, "-c after the first operand is the script's argument"),
    ("bash", ["--", "-c", "x"], DOES_NOT, "-- ends the options"),
    ("bash", ["-", "-c"], DOES_NOT, "- ends the options"),
    ("bash", ["-C", "x"], DOES_NOT, "-C is noclobber, not c"),
    ("bash", ["-l"], DOES_NOT, "no flag that runs text"),
    ("bash", ["-l1c"], DOES_NOT, "a cluster of letters only"),
    ("bash", ["--c"], DOES_NOT, "a long option"),
    ("bash", [], DOES_NOT, "no argument"),
    ("bash", ["x.sh"], DOES_NOT, "a script"),
    ("/bin/BASH", ["-c", "x"], DOES_NOT, "the case of a POSIX name is not folded"),
    # env and the program it starts
    ("/usr/bin/env", ["bash", "-c", "x"], RUNS, "env starts a shell"),
    ("env", ["sh", "-lc", "x"], RUNS, "env by its name"),
    ("/usr/bin/env", ["-i", "FOO=1", "bash", "-c", "x"], RUNS, "env options and assignments before the program"),
    ("env", ["-u", "HOME", "bash", "-c", "x"], RUNS, "-u takes the next argument as its value"),
    ("env", ["-S", "bash -c", "x"], RUNS, "-S splits its string into the program and its arguments"),
    ("env", ["--chdir", "/tmp", "bash", "-c", "x"], RUNS, "--chdir takes the next argument as its value (k10l0-5)"),
    ("env", ["--unset", "HOME", "bash", "-c", "x"], RUNS, "--unset takes the next argument as its value"),
    ("env", ["--split-string", "bash -c", "x"], RUNS, "--split-string is -S"),
    ("env", ["python3", "-c", "x"], DOES_NOT, "env starts no shell"),
    ("env", [None, "-c", "x"], DOES_NOT, "the program env starts is not known"),
    # cmd: /c or /k after other switches
    ("cmd", ["/c", "dir"], RUNS, "cmd /c"),
    ("cmd.exe", ["/C", "dir"], RUNS, "cmd.exe /C"),
    ("CMD.EXE", ["/c", "dir"], RUNS, "a Windows name in any case"),
    ("C" + ":\\Windows\\System32\\cmd.exe", ["/S", "/C", "dir"], RUNS, "/C after other switches (C09-5)"),
    ("cmd", ["/Q", "/D", "/E:ON", "/K", "dir"], RUNS, "/K after switches with values"),
    ("cmd", ["/cdir"], RUNS, "cmd reads /c glued to its text"),
    ("cmd", ["-c", "dir"], DOES_NOT, "cmd has no -c"),
    ("cmd", ["x.bat", "/c"], DOES_NOT, "an operand before /c"),
    ("cmd", ["/S"], DOES_NOT, "no /c or /k"),
    # PowerShell: a parameter is any prefix of its name, in any letter case
    ("powershell", ["-Command", "x"], RUNS, "-Command"),
    ("powershell", ["-command", "x"], RUNS, "any letter case"),
    ("powershell.exe", ["-c", "x"], RUNS, "the shortest abbreviation"),
    ("pwsh", ["-COM", "x"], RUNS, "an abbreviation in capitals"),
    ("pwsh", ["-NoProfile", "-NonInteractive", "-Command", "x"], RUNS, "-Command after switches"),
    ("pwsh", ["-ExecutionPolicy", "Bypass", "-c", "x"], RUNS, "a parameter that takes a value, then -c"),
    ("pwsh", ["-EncodedCommand", "eAA="], RUNS, "-EncodedCommand runs text"),
    ("powershell", ["-e", "eAA="], RUNS, "-e is -EncodedCommand"),
    ("powershell", ["-ec", "eAA="], RUNS, "-ec is -EncodedCommand"),
    ("pwsh", ["-cwa", "x"], RUNS, "-CommandWithArgs"),
    ("powershell", ["Get-ChildItem"], RUNS, "powershell runs a first argument that is no parameter as a command"),
    ("powershell", ["-NoProfile", "Get-ChildItem"], RUNS, "the same after a switch"),
    ("powershell", ["/Command", "x"], RUNS, "a parameter written with / is read as a first argument: a command"),
    ("pwsh", ["script.ps1"], DOES_NOT, "pwsh runs a first argument that is no parameter as a script file"),
    ("powershell", ["-File", "x.ps1"], DOES_NOT, "-File runs a script"),
    ("pwsh", ["-f", "x.ps1", "-c"], DOES_NOT, "-f is -File; what follows is the script's"),
    ("pwsh", ["-ex", "Bypass", "-f", "x.ps1"], DOES_NOT, "-ex is -ExecutionPolicy, not -EncodedCommand"),
    ("powershell", ["-NoProfile"], DOES_NOT, "no text"),
    # Programs that are no shell of the table, and what is no literal
    ("ls", ["-l"], DOES_NOT, "no shell"),
    ("python3", ["-c", "x"], DOES_NOT, "an interpreter, not a shell of the table"),
    ("sudo", ["sh", "-c", "x"], DOES_NOT, "only env is followed to the program it starts"),
    ("shell", ["-c", "x"], DOES_NOT, "the whole name, not a prefix"),
    ("", ["-c", "x"], DOES_NOT, "no program"),
    (None, ["-c", "x"], DOES_NOT, "a program that is no literal"),
)
