"""The two dialects a pattern of the schema is read in (the lead's ruling F7 on the review of AZL-40): Python's re, which
the loaders and the tests use, and ECMA-262 with the u flag, the dialect of JSON Schema patterns that an editor's
validator uses (no JavaScript engine is a dependency of the tests). neutral_problems names the parts of a pattern
whose meaning differs between the two; ecma_reading gives a Python pattern that reads a pattern as ECMA-262 does where
they differ (the classes \\s, \\d, \\w and their capitals, the dot and $), so the tests can hold a pattern to the loader
in both readings; in_ecma gives a schema whose patterns are read so."""
import re

# ECMA-262's \s: WhiteSpace (tab, vertical tab, form feed, space, no-break space, the zero width no-break space U+FEFF,
# the space separators) and LineTerminator (line feed, carriage return, the line and paragraph separators)
ECMA_SPACE = "\t\n\x0b\x0c\r \xa0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
_ECMA_SETS = {"s": ECMA_SPACE, "d": "0-9", "w": "0-9A-Za-z_"}
# What a dot does not match in ECMA-262 without the s flag (Python's dot leaves out the line feed alone)
ECMA_DOT = "[^\n\r\u2028\u2029]"
# The characters ECMA-262 with the u flag lets a backslash escape as themselves (SyntaxCharacter and /; - in a class)
_SYNTAX = frozenset("^$\\.*+?()[]{}|/")
_CONTROL = frozenset("nrtfv")
_QUANTIFIER = re.compile(r"\{[0-9]+(?:,[0-9]*)?\}")


def _atoms(pattern: str):
    """(atom, inside a class) of each part of pattern in order: an escape with what it escapes, or one character; the
    brackets of a class are atoms outside it"""
    index, inside = 0, False
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            size = {"x": 4, "u": 6}.get(pattern[index + 1: index + 2], 2)
            yield pattern[index: index + size], inside
            index += size
            continue
        if not inside and char == "[":
            yield char, False
            inside = True
        elif inside and char == "]":
            inside = False
            yield char, False
        else:
            yield char, inside
        index += 1


def _escape_problem(atom: str, inside: bool):
    """Why an escape reads differently in the two dialects (or is no escape of ECMA-262 with the u flag); None when it
    reads alike"""
    name = atom[1:]
    if name in _SYNTAX or (inside and name == "-") or name in _CONTROL:
        return None
    if re.fullmatch(r"x[0-9A-Fa-f]{2}|u[0-9A-Fa-f]{4}", name):
        return None
    return f"the escape {atom}"


def neutral_problems(pattern: str) -> list:
    """The parts of pattern whose meaning differs between Python's re and ECMA-262 with the u flag, each named: a class
    escape (\\s, \\S, \\w, \\W, \\d, \\D), an assertion escape (\\b, \\B, \\A, \\Z) or any other escape than a syntax
    character, a control letter, \\xHH and \\uHHHH; a dot or a $ outside a class; a group other than (?:...), (?=...)
    and (?!...) (inline flags, names, lookbehind); a class that begins with ] or holds an unescaped [; a brace or a ]
    that is no quantifier or class bracket. [] when it means the same in both"""
    problems, atoms = [], list(_atoms(pattern))
    position, first = 0, None  # first: the number of the first atom of the open class (after [ or [^), else None
    for number, (atom, inside) in enumerate(atoms):
        if atom.startswith("\\"):
            problems.append(_escape_problem(atom, inside))
        elif not inside and atom == "[":
            first = number + 1 + (atoms[number + 1: number + 2] == [("^", True)])
        elif inside and atom == "[":
            problems.append("a class with an unescaped [")
        elif not inside and atom == "]":
            if first is None:
                problems.append("a ] outside a class")
            elif number == first:
                problems.append("a class with nothing before its ] (Python reads the ] as a member)")
            first = None
        elif not inside and atom in (".", "$"):
            problems.append(f"the {atom} outside a class")
        elif not inside and atom == "(" and pattern[position + 1: position + 2] == "?":
            if pattern[position + 2: position + 3] not in (":", "=", "!"):
                problems.append(f"the group {pattern[position: position + 4]}")
        elif not inside and atom == "{" and not _QUANTIFIER.match(pattern, position):
            problems.append("a brace that is no quantifier")
        elif not inside and atom == "}" and not re.search(r"\{[0-9]+(?:,[0-9]*)?$", pattern[:position]):
            problems.append("a brace that is no quantifier")
        position += len(atom)
    return [problem for problem in problems if problem]


def _class_reading(items: list, negated: bool) -> str:
    """A class of ECMA-262 (its atoms, the brackets left out) as a Python pattern"""
    plain, complements = "", []
    for atom in items:
        name = atom[1:]
        if atom.startswith("\\") and name.lower() in _ECMA_SETS:
            if name.islower():
                plain += _ECMA_SETS[name]
            else:
                complements.append(_ECMA_SETS[name.lower()])
        else:
            plain += atom
    if not complements:
        return f"[{'^' if negated else ''}{plain}]"
    union = [f"[{plain}]"] if plain else []
    union += [f"[^{members}]" for members in complements]
    alternatives = "|".join(union)
    return f"(?!(?:{alternatives}))(?:[^\n]|\n)" if negated else f"(?:{alternatives})"


def ecma_reading(pattern: str) -> str:
    """pattern as ECMA-262 with the u flag reads it, written for Python's re: the classes \\s, \\d, \\w and their
    capitals are ECMA's (a blank is ECMA_SPACE, a digit and a word character ASCII), a dot leaves out ECMA's line
    terminators, and $ is the end of the value. ValueError for \\b and \\B (not read here)"""
    out, items, atoms = [], None, list(_atoms(pattern))
    for number, (atom, inside) in enumerate(atoms):
        if atom in ("\\b", "\\B"):
            raise ValueError("word boundaries are not read here")
        if not inside and atom == "[":
            items, negated = [], atoms[number + 1][0] == "^"
            continue
        if items is not None and not inside and atom == "]":
            out.append(_class_reading(items[1:] if negated else items, negated))
            items = None
        elif items is not None:
            items.append(atom)
        elif atom.startswith("\\") and atom[1:].lower() in _ECMA_SETS:
            out.append(_class_reading([atom], False))
        elif atom == ".":
            out.append(ECMA_DOT)
        elif atom == "$":
            out.append(r"\Z")
        else:
            out.append(atom)
    return "".join(out)


def in_ecma(schema):
    """schema with each pattern (the keyword's value, not a value named pattern in a default or an enum) read as
    ECMA-262 reads it (ecma_reading)"""
    if isinstance(schema, list):
        return [in_ecma(item) for item in schema]
    if not isinstance(schema, dict):
        return schema
    read = {}
    for keyword, value in schema.items():
        if keyword == "pattern" and isinstance(value, str):
            read[keyword] = ecma_reading(value)
        elif keyword in ("properties", "$defs"):
            read[keyword] = {name: in_ecma(inner) for name, inner in value.items()}
        elif keyword in ("default", "enum", "const", "examples"):
            read[keyword] = value
        else:
            read[keyword] = in_ecma(value)
    return read


def patterns_of(schema) -> list:
    """Every pattern of schema (the values of the keyword, in the order written)"""
    if isinstance(schema, list):
        return [pattern for item in schema for pattern in patterns_of(item)]
    if not isinstance(schema, dict):
        return []
    found = []
    for keyword, value in schema.items():
        if keyword == "pattern" and isinstance(value, str):
            found.append(value)
        elif keyword in ("properties", "$defs"):
            found += [pattern for inner in value.values() for pattern in patterns_of(inner)]
        elif keyword not in ("default", "enum", "const", "examples"):
            found += patterns_of(value)
    return found
