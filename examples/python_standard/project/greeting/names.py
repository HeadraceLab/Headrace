"""Names as a greeting writes them"""

DEFAULT_NAME = "friend"


def display_name(first: str, last: str = "") -> str:
    return f"{first} {last}".strip() or DEFAULT_NAME
