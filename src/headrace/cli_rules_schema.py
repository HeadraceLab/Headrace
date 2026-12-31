"""
CLI rules schema - the parser of headrace rules (check, schema) and headrace rules schema, which prints the JSON Schema of
the rules file, of a family file or of .headrace/enforcement.json (config_schema; brief schema of 2026-11-24, item 2)

rules schema reads no project: it prints what the table of keys gives. The options of rules check (a path other than
the current directory, --config, --families, --format json) are refused by it, and its own (--file, --family) by rules check, each with one error line and
exit code 2. Split out of cli.py, which calls add_rules_args and these two functions.
"""

import os
import sys

from .config_keys import FAMILIES
from .config_schema import DOCUMENTS, schema_text
from .visible import verb_for

_RULES, _FAMILY = DOCUMENTS[0], DOCUMENTS[1]
EXIT_USAGE = 2


def add_rules_args(subparsers) -> None:
    """The parser of headrace rules: the action, the options of rules check, and those of rules schema"""
    p = subparsers.add_parser("rules", help="check the rules file and the enforcement layer configuration, or print "
                                            "the JSON Schema of the rules files")
    p.add_argument("action", choices=["check", "schema"], help="rules action")
    p.add_argument("path", nargs="?", default=".", help="project path")
    p.add_argument("--config", "-c", help="rules file path")
    p.add_argument("--families", action="store_true", help="also print, for each language family of the project, "
                                                           "every per-language key with its value in effect, its "
                                                           "source and the reach of the shared value")
    p.add_argument("--format", "-f", choices=["text", "json"], default="text", help="output format")
    p.add_argument("--file", choices=list(DOCUMENTS), default=None,
                   help=f"rules schema: the file whose schema is printed (default {_RULES}; {_FAMILY} needs --family)")
    p.add_argument("--family", choices=list(FAMILIES), default=None,
                   help="rules schema: the language family of the family file (implies --file family)")


def _usage_error(message: str) -> int:
    print(f"error: {message}", file=sys.stderr)
    return EXIT_USAGE


def check_refuses(args) -> bool:
    """Whether rules check was given an option of rules schema, after printing the error line"""
    given = [option for option, value in (("--file", args.file), ("--family", args.family)) if value is not None]
    if given:
        _usage_error(f"{' and '.join(given)} {verb_for(len(given), 'belongs')} to rules schema, not rules check")
    return bool(given)


def schema_command(args) -> int:
    """headrace rules schema: print the schema of the file --file names (a family file's with --family); exit code 0,
    2 for an option it does not take"""
    here = os.path.realpath(args.path) == os.path.realpath(".")  # the default ., or another name of it (./, its path)
    stray = [option for option, value in (("a path", not here), ("--config", args.config is not None),
                                          ("--families", args.families), ("--format json", args.format != "text"))
             if value]
    if stray:
        verb = verb_for(len(stray), "belongs")
        return _usage_error(f"rules schema reads no project and prints JSON: {', '.join(stray)} {verb} to rules "
                            "check")
    document = args.file or (_FAMILY if args.family else _RULES)
    if document == _FAMILY and args.family is None:
        return _usage_error(f"rules schema --file {_FAMILY} needs --family (one of {', '.join(FAMILIES)})")
    if document != _FAMILY and args.family is not None:
        return _usage_error(f"--family names the family of a family file (--file {_FAMILY})")
    sys.stdout.write(schema_text(document, args.family))
    return 0
