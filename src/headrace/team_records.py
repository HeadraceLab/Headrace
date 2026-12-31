"""
Team records - the records of the team rules (RuleVersion, TeamRule) and their reading from and writing to JSON

Reading validates every field and raises TeamDataError on invalid content; unknown fields are ignored. Split out of
team.py, which re-exports every name.
"""

import json
import re
from typing import Dict, List, Optional
from dataclasses import dataclass, field


# A version number x.y.z: at most nine digits a part, a bound int() takes on every interpreter (12-8: a part of 5,000
# digits passed and int() raised beyond 4,300 digits)
VERSION_PART_DIGITS = 9
VERSION_PART_LARGEST = 10 ** VERSION_PART_DIGITS - 1
VERSION_PATTERN = re.compile(r"^(\d{1,%d})\.(\d{1,%d})\.(\d{1,%d})$" % ((VERSION_PART_DIGITS,) * 3))


@dataclass
class RuleVersion:
    """Rule version"""
    version: str
    content: Dict
    author: str
    timestamp: str
    hash: str
    description: str = ""


@dataclass
class TeamRule:
    """Team rule"""
    name: str
    description: str
    versions: List[RuleVersion] = field(default_factory=list)
    current_version: str = "1.0.0"
    authors: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)


class TeamDataError(ValueError):
    """The team rules file or the history file cannot be read, or its content is invalid"""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise TeamDataError(message)


def _is_str_list(value) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _content_problem(content) -> Optional[str]:
    """Rule content must be an object that can be serialized to JSON"""
    if not isinstance(content, dict):
        return "rule content must be an object"
    try:
        json.dumps(content, sort_keys=True)
    except (TypeError, ValueError) as e:
        return f"rule content cannot be serialized to JSON: {e}"
    return None


def _version_from_data(data, where: str) -> RuleVersion:
    _require(isinstance(data, dict), f"{where} must be an object")
    for key in ("version", "author", "timestamp", "hash"):
        _require(isinstance(data.get(key), str), f"{where}: {key} must be a string")
    _require(_content_problem(data.get("content")) is None, f"{where}: content must be an object")
    description = data.get("description", "")
    _require(isinstance(description, str), f"{where}: description must be a string")
    # Unknown fields are ignored
    return RuleVersion(version=data["version"], content=data["content"], author=data["author"],
                       timestamp=data["timestamp"], hash=data["hash"], description=description)


def _rule_from_data(name: str, data) -> TeamRule:
    where = f"rule {name}"
    _require(isinstance(data, dict), f"{where} must be an object")
    description = data.get("description", "")
    versions = data.get("versions", [])
    current = data.get("current_version", "1.0.0")
    authors = data.get("authors", [])
    tags = data.get("tags", [])
    _require(isinstance(description, str), f"{where}: description must be a string")
    _require(isinstance(versions, list), f"{where}: versions must be an array")
    _require(isinstance(current, str) and VERSION_PATTERN.match(current) is not None,
             f"{where}: current_version must be a version number of the form x.y.z")
    _require(_is_str_list(authors), f"{where}: authors must be an array of strings")
    _require(_is_str_list(tags), f"{where}: tags must be an array of strings")
    return TeamRule(name=name, description=description,
                    versions=[_version_from_data(v, f"{where}, version {i + 1}") for i, v in enumerate(versions)],
                    current_version=current, authors=list(authors), tags=list(tags))


def _rule_to_data(rule: TeamRule) -> Dict:
    return {
        "name": rule.name,
        "description": rule.description,
        "versions": [
            {
                "version": v.version,
                "content": v.content,
                "author": v.author,
                "timestamp": v.timestamp,
                "hash": v.hash,
                "description": v.description,
            }
            for v in rule.versions
        ],
        "current_version": rule.current_version,
        "authors": rule.authors,
        "tags": rule.tags,
    }
