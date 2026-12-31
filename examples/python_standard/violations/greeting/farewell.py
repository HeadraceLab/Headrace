# Wrong on purpose: a name that breaks the Python naming conventions. The finding comes from Python's built-in
# default styles, which apply with or without a rules file, so it is the same without one. What the template
# python_standard adds is the rules file: it writes those styles into .headrace/rules.yaml, where the project can
# change them, and in a project of several language families it writes the python family's rules into
# .headrace/rules.python.yaml.

"""Farewell messages"""


def sayGoodbye(name: str) -> str:
    return f"Goodbye, {name}!"
