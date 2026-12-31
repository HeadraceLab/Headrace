"""
Config form - the shape of the form {append: [...]} of a list of the rules files (the designer's answer 4.2 and his Q1
of 2026-12-01; config_lists says where a list takes it and what it adds to): a mapping of the one key append whose
value is the key's plain value. appended is its one test, for every reader (the loader through config_lists, the
test-file check, the deviations, the lint); form_schema gives the same shape to the JSON schema; append_form writes
it. A key of the project's own beside append is not read (config_own_keys). It depends on nothing but that predicate, so
the checks may read it (the layer check_base).
"""

from typing import Any, Dict, Optional

from .config_own_keys import without_own_keys

APPEND_KEY = "append"
# The form as the documents and messages write it
FORM_WRITTEN = "{" + APPEND_KEY + ": [...]}"


def appended(value: Any) -> Optional[Any]:
    """The entries of an append form, None for any other value: the one test of the form, for every reader. The shape
    is the one form_schema gives the JSON schema: a mapping of the one key append whose value is the key's plain value,
    judged by the rule that value has; a mapping there (the form again, or any other) is never a plain list, so the
    whole value is no form and is the key's wrong value (the review's H1 of the stream append)"""
    value = without_own_keys(value)  # the project's own keys are not read (config_own_keys)
    if isinstance(value, dict) and set(value) == {APPEND_KEY} and not isinstance(value[APPEND_KEY], dict):
        return value[APPEND_KEY]
    return None


def append_form(entries) -> Dict:
    """The append form of entries, as a writer writes it (the loader, init's names proposal)"""
    return {APPEND_KEY: list(entries)}


def form_schema(entries: Dict) -> Dict:
    """The JSON schema of the append form around entries, the schema of the key's plain value (never one holding the
    form): the shape appended reads, for the schema generator (config_schema). The empty list is taken besides, whatever
    the plain value's own rule: an empty form adds nothing and is valid (the designer's note on reading 14 of
    2026-12-03; config_lists.with_appended)"""
    plain = {name: value for name, value in entries.items() if name != "description"}
    added = {"anyOf": [plain, EMPTY_LIST], **{name: value for name, value in entries.items() if name == "description"}}
    return {"type": "object", "properties": {APPEND_KEY: added}, "required": [APPEND_KEY],
            "additionalProperties": False}


# The schema of the empty list, the one value of the form taken whatever the plain value's rule
EMPTY_LIST = {"type": "array", "maxItems": 0}
