"""
CLI options - the options several commands of the command line share: --plain and --no-plain, given to the program
and to every command (cli_plain), and --external-commands, given to the three commands that check (check, report and
pre-commit; the designer's answer 40)

--external-commands=sha256:<hex> is the host's consent at the command line: with it the program a second opinion of
the rules names may run, for this call, its project and the command of that identity (core_second_opinion_host; the
digest headrace rules check prints). Given without a digest it enables nothing and the reason says what to give. No
other command takes it: nothing that is no check starts a program.
"""
from headrace.cli_plain import add_plain_option
from headrace.core_second_opinion_host import BARE, OPTION

# The commands that take the option: those whose result is a check's verdict
EXTERNAL_COMMANDS = ("check", "report", "pre-commit")
EXTERNAL_HELP = ("let the program the rules name as second_opinion run for this check, when DIGEST is its identity as "
                 "headrace rules check prints it (the host's consent, as the item of HEADRACE_EXTERNAL_COMMANDS is)")


def explicit_values(argv):
    """argv with a bare --external-commands written as --external-commands= (an empty digest, which names no command):
    the option takes a value only in its = form, so a bare option never takes the next argument, such as the path of
    `headrace check --external-commands .`, as its digest (the trap the lead named on 2026-12-22). Arguments after
    -- are left as they are"""
    shown, past = [], False
    for item in argv:
        past = past or item == "--"
        name, _, value = item.partition("=")
        # an abbreviation is the option too, as argparse reads it (no other option of the three commands begins with
        # a prefix of it: tests/test_k9_consent_names_the_command.py), so it takes its digest only in the = form
        shown.append(f"{OPTION}={value}" if not past and len(name) > 2 and OPTION.startswith(name) else item)
    return shown


def add_common_options(parser, subparsers) -> None:
    """The plain text mode on the program and on every command, before or after the command (G-27); the option of
    external commands on EXTERNAL_COMMANDS"""
    for command in (parser, *subparsers.choices.values()):
        add_plain_option(command)
    for name in EXTERNAL_COMMANDS:
        subparsers.choices[name].add_argument(OPTION, nargs="?", const=BARE, default=None, metavar="DIGEST",
                                              help=EXTERNAL_HELP)
