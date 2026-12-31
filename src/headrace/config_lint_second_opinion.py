"""headrace rules check on the second opinion (the design of 2026-11-28, sections 1.5 and D3.6): one line that names the
command of the rules and says whether the host has enabled external commands for this project, and the line of the
item of HEADRACE_EXTERNAL_COMMANDS that consents to that command (design K9, line A: the digest the host sets, made
by core_second_opinion_host.program_identity). rules check never runs a program; the lines say what a check would
do."""
from typing import Callable, Dict, Optional

from headrace.config_second_opinion import PROTECT_ALONE, SECTION, opinion_text, shown_command
from headrace.core_second_opinion_host import OPTION, consent_for, consent_item

# The line of a command the host has not enabled: an info, and with required true a warning that ends REQUIRED_TAIL
NOT_RUN = ("second_opinion: the rules name the command {command} ('{name}'); external commands are not enabled for "
           "this project on this host, so it is not run")
REQUIRED_TAIL = " and no file passes until it is"
# The line of a command the host has enabled: an info that names the argument list and what enabled it
RUN = ("second_opinion: the rules name the command {command} ('{name}'); external commands are enabled for this "
       "project on this host by {by}, so a check runs it")
# The end of the line on a program inside the project that safe_write leaves open, with required: true (an error)
REPLACEABLE_TAIL = ("; with required: true this is an error, since a required opinion that an agent can replace "
                    "decides "
                    "nothing")
# The line of the item that consents to the command (always an info: it is what the host sets, given or not)
# Labelled by the setting they concern, as the host gives them (not by the section, whose lines say what the command
# could run): the variable's item, and the option's form, each on a line of its own
ITEM = ("HEADRACE_EXTERNAL_COMMANDS: the item {item} consents to the command the rules name as second_opinion, for "
        "this project on this host; its digest changes whenever the command or a program kept in the project changes")
# The line of the same consent given by the option of the command line, on a line of its own (the designer's
# condition on his answer 10 (a) of 2026-12-22: rules check prints what to give; the API takes the same digest)
OPTION_ITEM = ("--external-commands: {option} on check, report or pre-commit consents to the same command for one "
               "call")
# The line of a command whose consent is refused for a reason of its own (another command; a program that cannot be
# consented to): a warning, never silence
REFUSED = "second_opinion: the host's consent does not reach the command the rules name now, {command} ('{name}'): {why}"
# The line of an opinion whose command cannot be used (the loader's error says what is wrong with it)
UNUSABLE = ("second_opinion: the rules name a second opinion ('{name}') whose command is not a list of arguments, so "
            "it cannot be asked")


def lint_second_opinion(config: Dict, add: Callable, root=None, raw=None) -> None:
    """The line of the second opinion the rules name (none without one). root: the project directory, by which the
    host's variable enables external commands (rules check has no option that does); raw: the rules file as written,
    whose second_opinion.protect protects nothing when the section names no opinion (a warning)"""
    opinion = config.get(SECTION)
    if not opinion:
        section = raw.get(SECTION) if isinstance(raw, dict) else None
        if isinstance(section, dict) and section.get("protect") is not None:
            add("warning", PROTECT_ALONE)
        return
    consent = consent_for(root, opinion["command"]) if root is not None and opinion.get("command") else None
    by: Optional[str] = consent.by if consent is not None else None
    required = bool(opinion.get("required"))
    from headrace.core_second_opinion_lines import program_line, protect_lines  # what is closed (answer Q5)
    for line in protect_lines(opinion, root) if root is not None else ():
        add("warning", line)
    if opinion.get("command") is None:
        add("warning" if required else "info",
            UNUSABLE.format(name=opinion["name"]) + (REQUIRED_TAIL.replace("until it is", "until it can") * required))
        return
    command = opinion_text(shown_command(opinion["command"]))  # a line for a person
    if by is not None:
        add("info", RUN.format(command=command, name=opinion["name"], by=by))
    else:
        add("warning" if required else "info", NOT_RUN.format(command=command, name=opinion["name"])
            + REQUIRED_TAIL * required)
        if consent is not None and consent.why_not:
            add("warning", REFUSED.format(command=command, name=opinion["name"], why=consent.why_not))
    item = consent_item(root, consent.identity) if consent is not None else None
    if item is not None:
        add("info", ITEM.format(item=item))
        add("info", OPTION_ITEM.format(option=f"{OPTION}={consent.identity.digest}"))
    answer = program_line(opinion["command"], opinion, root) if root is not None else None
    if answer is not None:  # open: the designer's case; cannot tell: a warning, never above his letter (the lead)
        kind, line = answer
        error = kind == "open" and required  # the whole project closed: one info line (the designer's reply 12)
        level = "error" if error else "info" if kind in ("outside", "whole") else "warning"  # never silence (M2)
        add(level, line + REPLACEABLE_TAIL * (kind == "open" and required))
