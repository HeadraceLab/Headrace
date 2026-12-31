"""
CLI plain - the plain text mode of the command line (G-27): the one table of the symbols the text outputs print and
the ASCII form of each, and the streams of a command that print the plain forms

`headrace <command> --plain`, or HEADRACE_PLAIN=1 for every command (1 is the one value that turns it on: 0, an empty
value and any other read as off), gives the text for a person with each symbol of SYMBOLS replaced by its form;
`--no-plain` keeps the symbols. The command line beats the variable in both directions, and the two options together
are a usage error. No output function replaces a symbol by itself: main() puts the command's standard
output and error behind PlainStream, and what is written to a file (the Markdown report) goes through plain_text. The
structured outputs do not change: the JSON of the command line is ASCII only (utils.json_output), and the MCP answers
and the Python API's values never pass here. The HTML report and the Mermaid diagrams, which a browser or a renderer
reads, are written as they are (print_as_is).
"""

import contextlib
import os
import sys
from typing import Iterator

# The one table and its use, in a module the hooks import as well
from headrace.plain_symbols import PLAIN_ENV, SYMBOLS, plain_text  # noqa: F401


def add_plain_option(parser) -> None:
    """The one definition of --plain and --no-plain, given to the program and to each command (headrace --plain check
    and headrace check --plain alike): options that are absent from the arguments unless given, so a command's own
    default cannot undo the program's"""
    import argparse
    parser.add_argument("--plain", action="store_true", default=argparse.SUPPRESS,
                        help="print ASCII words in place of the symbols")
    parser.add_argument("--no-plain", action="store_true", default=argparse.SUPPRESS,
                        help="print the symbols, also when HEADRACE_PLAIN=1 is set")


# The usage error of the two options together, in argparse's words for options that exclude each other
BOTH_OPTIONS = "argument --no-plain: not allowed with argument --plain"


def both_options(args) -> bool:
    """Whether --plain and --no-plain were both given (at either level: headrace --plain check --no-plain too)"""
    return bool(getattr(args, "plain", False)) and bool(getattr(args, "no_plain", False))


def parsed_arguments(parser, argv=None):
    """parser.parse_args(argv), with --plain and --no-plain together a usage error (argparse's exit code 2), given
    with the usage of the command when there is one, as argparse gives its own"""
    import argparse
    args = parser.parse_args(argv)
    if both_options(args):
        commands = next((action.choices for action in parser._actions
                         if isinstance(action, argparse._SubParsersAction)), {})
        commands.get(getattr(args, "command", None), parser).error(BOTH_OPTIONS)
    return args


def plain_requested(args=None) -> bool:
    """Whether the command runs in the plain mode: its --plain option, else not with --no-plain, else HEADRACE_PLAIN=1"""
    if getattr(args, "plain", False):
        return True
    return not getattr(args, "no_plain", False) and os.environ.get(PLAIN_ENV) == "1"


class PlainStream:
    """A text stream that writes the plain form of what it is given to the stream it wraps"""

    def __init__(self, stream) -> None:
        self.wrapped = stream

    def write(self, text: str) -> int:
        return self.wrapped.write(plain_text(text))

    def __getattr__(self, name: str):
        return getattr(self.wrapped, name)


def active() -> bool:
    """Whether the current standard output is in the plain mode"""
    return isinstance(sys.stdout, PlainStream)


@contextlib.contextmanager
def plain_output(enabled: bool) -> Iterator[None]:
    """Standard output and error in the plain mode while the block runs, when enabled and not already so"""
    if not enabled or active():
        yield
        return
    saved = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = PlainStream(sys.stdout), PlainStream(sys.stderr)
    try:
        yield
    finally:
        sys.stdout, sys.stderr = saved


def written_text(text: str, follows: bool = True) -> str:
    """What a command writes to a file: the plain form in the plain mode when the output follows it"""
    return plain_text(text) if follows and active() else text


def print_as_is(text: str) -> None:
    """Print text to standard output without the plain mode (an HTML report, a Mermaid diagram)"""
    stream = sys.stdout.wrapped if active() else sys.stdout
    print(text, file=stream)


def replace_unencodable() -> None:
    """Standard output and error never fail on a character their encoding cannot show (it is replaced); outside
    Windows the stream's own encoding is kept, on Windows it is UTF-8"""
    for stream in (sys.stdout, sys.stderr):
        try:
            if sys.platform == "win32":
                stream.reconfigure(encoding="utf-8", errors="replace")
            else:
                stream.reconfigure(errors="replace")
        except Exception:
            pass
