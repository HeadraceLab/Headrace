"""What the tests of the scan caches set of headrace.derived, in one place: another program's token, to write entries as
a Headrace of other code would, and no token at all."""


def another_program(patch) -> None:
    """Entries written while patch holds are those of another program: the key of each holds another token
    (patch: a pytest MonkeyPatch, or its context)"""
    from headrace import derived
    patch.setattr(derived, "program_token", lambda: "another-program")


def no_program_token(patch) -> None:
    """No token of the program could be made when it was loaded, and nothing has been said of it yet"""
    from headrace import derived
    patch.setattr(derived, "_AT_LOAD", None)
    patch.setattr(derived, "_off", derived.NO_TOKEN)
    patch.setattr(derived, "_said", False)
