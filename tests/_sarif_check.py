"""A checker of the SARIF 2.1.0 subset Headrace writes (no dependency): for each object kind it writes, the properties
the standard requires, the types and value sets of the properties it uses, and no property the standard does not
define for that object (the standard's schema closes its objects; extra data belongs in a property bag,
`properties`), as the OASIS standard of SARIF version 2.1 defines them."""
import re
from typing import Any, Dict, List

LEVELS = ("none", "note", "warning", "error")
BASELINE_STATES = ("new", "unchanged", "updated", "absent")
# A URI reference; Headrace writes relative references, every character outside the unreserved and reserved sets
# percent-encoded (RFC 3986)
_URI = re.compile(r"^(?:[A-Za-z0-9\-._~!$&'()*+,;=:@/]|%[0-9A-Fa-f]{2})*$")
# The properties each object may carry (the standard's), and those it must carry
ALLOWED: Dict[str, tuple] = {
    "log": ("version", "$schema", "runs", "inlineExternalProperties", "properties"),
    "run": ("tool", "invocations", "results", "originalUriBaseIds", "properties", "artifacts", "language"),
    "tool": ("driver", "extensions", "properties"),
    "driver": ("name", "version", "semanticVersion", "rules", "notifications", "fullName", "organization",
               "informationUri", "properties"),
    "rule": ("id", "name", "shortDescription", "fullDescription", "defaultConfiguration", "help", "helpUri",
             "properties"),
    "message": ("text", "markdown", "id", "arguments", "properties"),
    "configuration": ("enabled", "level", "rank", "parameters", "properties"),
    "result": ("ruleId", "ruleIndex", "rule", "kind", "level", "message", "locations", "baselineState",
               "properties", "fingerprints", "partialFingerprints"),
    "location": ("id", "physicalLocation", "logicalLocations", "message", "properties"),
    "physical": ("artifactLocation", "region", "contextRegion", "address", "properties"),
    "artifact": ("uri", "uriBaseId", "index", "description", "properties"),
    "region": ("startLine", "startColumn", "endLine", "endColumn", "properties"),
    "invocation": ("executionSuccessful", "exitCode", "toolExecutionNotifications",
                   "toolConfigurationNotifications", "commandLine", "arguments", "properties"),
    "notification": ("message", "level", "locations", "descriptor", "properties"),
}
REQUIRED = {"log": ("version", "runs"), "run": ("tool",), "tool": ("driver",), "driver": ("name",), "rule": ("id",),
            "result": ("message",), "invocation": ("executionSuccessful",), "notification": ("message",),
            "multiformat": ("text",)}


def _object(problems: List[str], where: str, kind: str, value: Any) -> bool:
    if not isinstance(value, dict):
        problems.append(f"{where}: not an object")
        return False
    allowed = ALLOWED.get(kind, ("text", "markdown", "properties"))
    problems.extend(f"{where}: {key} is no property of a {kind} object" for key in value if key not in allowed)
    problems.extend(f"{where}: {key} is required" for key in REQUIRED.get(kind, ()) if key not in value)
    if "properties" in value and not isinstance(value["properties"], dict):
        problems.append(f"{where}.properties: a property bag is an object")
    return True


def _message(problems, where, value, kind="message"):
    if _object(problems, where, kind, value) and not isinstance(value.get("text", value.get("id")), str):
        problems.append(f"{where}: a message has a text or an id")


def _location(problems, where, value):
    if not _object(problems, where, "location", value):
        return
    physical = value.get("physicalLocation", {})
    if _object(problems, f"{where}.physicalLocation", "physical", physical):
        artifact = physical.get("artifactLocation", {})
        if _object(problems, f"{where}.artifactLocation", "artifact", artifact):
            if not isinstance(artifact.get("uri"), str) or not _URI.match(artifact["uri"]):
                problems.append(f"{where}: uri {artifact.get('uri')!r} is not a percent-encoded URI reference")
        region = physical.get("region")
        if region is not None and _object(problems, f"{where}.region", "region", region):
            if not isinstance(region.get("startLine"), int) or region["startLine"] < 1:
                problems.append(f"{where}: startLine is an integer of 1 or more")


def _result(problems, where, value, rules):
    if not _object(problems, where, "result", value):
        return
    _message(problems, f"{where}.message", value.get("message"))
    if value.get("level", "warning") not in LEVELS:
        problems.append(f"{where}: level {value.get('level')!r}")
    if "baselineState" in value and value["baselineState"] not in BASELINE_STATES:
        problems.append(f"{where}: baselineState {value['baselineState']!r}")
    index = value.get("ruleIndex")
    if index is not None and not (isinstance(index, int) and 0 <= index < len(rules)
                                  and rules[index].get("id") == value.get("ruleId")):
        problems.append(f"{where}: ruleIndex {index!r} does not name the rule {value.get('ruleId')!r}")
    for number, location in enumerate(value.get("locations", [])):
        _location(problems, f"{where}.locations[{number}]", location)


def _driver(problems, value):
    if not _object(problems, "driver", "driver", value) or not isinstance(value.get("name"), str):
        return []
    rules = value.get("rules", [])
    for number, rule in enumerate(rules):
        if _object(problems, f"rules[{number}]", "rule", rule):
            for key in ("shortDescription", "fullDescription"):
                if key in rule:
                    _message(problems, f"rules[{number}].{key}", rule[key], "multiformat")
            configuration = rule.get("defaultConfiguration", {})
            if _object(problems, f"rules[{number}].defaultConfiguration", "configuration", configuration) \
                    and configuration.get("level", "warning") not in LEVELS:
                problems.append(f"rules[{number}]: level {configuration.get('level')!r}")
    if len({rule.get("id") for rule in rules}) != len(rules):
        problems.append("driver: two rules with one id")
    return rules


def _invocation(problems, where, value):
    if not _object(problems, where, "invocation", value):
        return
    if not isinstance(value.get("executionSuccessful"), bool):
        problems.append(f"{where}: executionSuccessful is a boolean")
    if "exitCode" in value and not isinstance(value["exitCode"], int):
        problems.append(f"{where}: exitCode is an integer")
    for number, item in enumerate(value.get("toolExecutionNotifications", [])):
        if _object(problems, f"{where}.notifications[{number}]", "notification", item):
            _message(problems, f"{where}.notifications[{number}].message", item.get("message"))
            if item.get("level", "warning") not in LEVELS:
                problems.append(f"{where}.notifications[{number}]: level {item.get('level')!r}")
            for place, location in enumerate(item.get("locations", [])):
                _location(problems, f"{where}.notifications[{number}].locations[{place}]", location)


def sarif_problems(log: Any) -> List[str]:
    """What breaks the standard's rules in a log (an empty list for a valid one)"""
    problems: List[str] = []
    if not _object(problems, "log", "log", log):
        return problems
    if log.get("version") != "2.1.0":
        problems.append("log: version is 2.1.0")
    runs = log.get("runs")
    if not isinstance(runs, list) or not runs:
        return problems + ["log: runs is a non-empty array"]
    for run in runs:
        if not _object(problems, "run", "run", run) or not _object(problems, "tool", "tool", run.get("tool", {})):
            continue
        rules = _driver(problems, run["tool"].get("driver"))
        for number, result in enumerate(run.get("results", [])):
            _result(problems, f"results[{number}]", result, rules)
        for number, invocation in enumerate(run.get("invocations", [])):
            _invocation(problems, f"invocations[{number}]", invocation)
    return problems
