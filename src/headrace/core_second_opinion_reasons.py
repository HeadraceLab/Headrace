"""Core second opinion reasons - the words Headrace writes when a second opinion gives no answer (core_second_opinion;
moved out of it with no change of behaviour by stream size-headroom, queue row SZ-1): the word of each reason with its
sentence, the notes, the finding of a required opinion, and what a person does."""
from typing import Dict

from . import core_second_opinion_host as host

# Why an opinion was not given: the word of the result's field -> the reason for a person (design 2.4, addition A1)
NOT_ENABLED, BAD_SETTING, NOT_FOUND, NOT_EXECUTABLE, FAILED = (
    "not_enabled", "bad_setting", "not_found", "not_executable", "failed")
TIMED_OUT, OVER_MEMORY, TOO_MUCH_OUTPUT, NO_JSON, NO_MATCH = (
    "timed_out", "over_memory", "too_much_output", "no_json", "no_match")
TOO_LARGE, DISABLED, OVER_BUDGET, CANNOT_TELL = "too_large", "disabled", "over_budget", "cannot_tell"
REASONS: Dict[str, str] = {
    NOT_ENABLED: "external commands are not enabled for this project on this host",
    BAD_SETTING: "second_opinion.command is not a list of arguments",
    NOT_FOUND: "the command '{command}' was not found",
    NOT_EXECUTABLE: "the command '{command}' cannot be run: {detail}",
    CANNOT_TELL: "whether the command '{command}' is there cannot be told: {detail}",
    FAILED: "the command ended with {detail}",
    TIMED_OUT: "the command did not finish in {seconds:g} seconds",
    OVER_MEMORY: "the command used more than {megabytes:g} MB",
    TOO_MUCH_OUTPUT: "the command printed more than {kilobytes:g} KB",
    NO_JSON: "the command printed {detail}",
    NO_MATCH: "the answer does not match format 1: {detail}",
    TOO_LARGE: "the file is larger than {kilobytes:g} KB",
    DISABLED: "the command failed at a limit {failures} times in a row; it is tried again in {seconds:d} seconds",
    OVER_BUDGET: (f"the command has run for more than {{seconds:g}} seconds in this call; raise {host.BUDGET_ENV} or "
                  "narrow the call"),
}
# The limit failures, which count toward the breaker (row 6 of the design's 2.4)
LIMIT_FAILURES = (TIMED_OUT, OVER_MEMORY, TOO_MUCH_OUTPUT)
# The ends of a run that started no program: the field of such an outcome names no command and no program (design K9)
NOT_STARTED = (NOT_FOUND, NOT_EXECUTABLE, CANNOT_TELL)
# The sentence of not_enabled where the host's consent does not reach the command the rules name: the same word, and
# which (core_second_opinion_host.consent_for: enabled for another command; a program that cannot be consented to)
WHY_NOT = "{reason}: {why}"

# The reason in the list of what a check would leave out (core_second_opinion.starting_no_program), of a program that only
# a check starts: no word of a result's field, since no result has it (the designer, 2026-12-25: "either run that step or
# say that the list cannot know")
NOT_KNOWN = "not_known"
NOT_KNOWN_HERE = "only a check of this code starts its command; whether it answers is not known here"

# The skipped_checks note of an opinion that was not given, and of a file outside second_opinion.files
NOTE = "second opinion of '{name}' ({reason})"
NOTE_LABEL = "second opinion"
OUTSIDE_FILES_NOTE = "second opinion (the file is outside second_opinion.files)"
# The finding Headrace makes of an opinion that is required and was not given (reading R7), and what a person does
REQUIRED = "the second opinion of '{name}' is required and was not given: {reason}"
_OR_NOT_REQUIRED = "or set second_opinion.required: false in the rules file"
ENABLE_ADVICE = ("the rules name the command {command}, whose identity is {digest}; a person enables it for this "
                 "project on this host (the item of HEADRACE_EXTERNAL_COMMANDS that headrace rules check prints, or "
                 f"--external-commands={{digest}} on the command line), {_OR_NOT_REQUIRED}")
# Where the command's identity cannot be made (its program, kept in the project, cannot be read): no option to type
READ_ADVICE = ("the rules name the command {command}, whose program kept in the project cannot be read, so it cannot "
               f"be consented to; make it readable within the cap on a source file, {_OR_NOT_REQUIRED}")
SETTING_ADVICE = ("write second_opinion.command as a list of arguments, such as [\"tools/second-opinion\", "
                  f"\"--strict\"], {_OR_NOT_REQUIRED}")
_ANSWER_ADVICE = ("repair the command {command}: an answer is exit code 0 and, on standard output, one JSON object of "
                  f"format 1 (CONFIG.md, section 18), {_OR_NOT_REQUIRED}")
# What a person does about each of the other reasons ({command}: the argument list as a person reads it)
ADVICE: Dict[str, str] = {
    NOT_FOUND: ("install the command {command} on this host (a bare name is looked up on the search path, a name "
                f"with a slash in the project directory), {_OR_NOT_REQUIRED}"),
    NOT_EXECUTABLE: f"make the command {{command}} a program this host can start, {_OR_NOT_REQUIRED}",
    CANNOT_TELL: f"make the way to the command {{command}} searchable for Headrace's user, {_OR_NOT_REQUIRED}",
    FAILED: _ANSWER_ADVICE, NO_JSON: _ANSWER_ADVICE, NO_MATCH: _ANSWER_ADVICE,
    **{reason: (f"the check may be made again; the limit is the host's ({variable}), and the command {{command}} "
                f"must answer within it, {_OR_NOT_REQUIRED}")
       for reason, variable in ((TIMED_OUT, host.TIMEOUT_ENV), (OVER_MEMORY, host.MEMORY_ENV),
                                (TOO_MUCH_OUTPUT, host.MAX_KB_ENV))},
    TOO_LARGE: (f"leave the file out of second_opinion.files, or let the host raise {host.MAX_KB_ENV}, "
                f"{_OR_NOT_REQUIRED}"),
    DISABLED: ("a person must act: the command {command} failed at a limit of the host again and again, and no file "
               f"is asked about until it is tried again; repair the command or its limits, {_OR_NOT_REQUIRED}"),
    OVER_BUDGET: (f"the host raises {host.BUDGET_ENV}, or the call is narrowed to fewer files (a directory below the "
                  f"project, second_opinion.files, check --base), {_OR_NOT_REQUIRED}"),
}


# What the message of a blocked write adds when a required opinion was not given (the design's 4.4; the lead's ruling
# on the security review, 2026-11-30): the reason, and what may be done
ABSENT = "; the second opinion of '{name}' was not given ({reason}){tail}"
AGAIN = ": the call may be made again"
PERSON = ": a person must act"
