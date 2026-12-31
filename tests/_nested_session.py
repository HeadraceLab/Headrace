"""The two kinds of MCP session of the W30 tests, on the in-process server of _mcp_client: the server bound by
HEADRACE_PROJECT ("env"), and a roots session whose root the client names ("roots", started in an empty directory)."""
import json
import re

from _mcp_client import INITIALIZED, Client, call, initialize, roots_answer
from _nested_tree import BAD, TARGET

SESSIONS = ("env", "roots")
PATH_TOOLS = ("pre_flight_check", "check_new_code", "check_file", "enforcement_check", "safe_write")
TOOLS = PATH_TOOLS + ("check_dependency",)


# The sum of the points a reason gives since the feature wishes of 2026-11-20 (W1, ruling A5), for example
# ": size 60 + duplication 20 (capped) + test_presence 5 = 85"
_TERM = r"[a-z_]+ \d+(?: \(capped\))?"
_POINTS = re.compile(rf": {_TERM}(?: \+ {_TERM})*(?: = \d+(?:, counted as 100)?)?(?=, does not pass\)|\)|$)")


def _as_before_steps_2_and_3(payload):
    """An enforcement answer as it was before steps 2 and 3 of the result design: enforcement_check without its
    appended file and thresholds and with not_checked read as main's passed (Part B 9); safe_write without its check"""
    if "action_taken" in payload:
        payload = {key: value for key, value in payload.items() if key not in ("file", "thresholds")}
        payload["action_taken"] = "passed" if payload["action_taken"] == "not_checked" else payload["action_taken"]
    if "action" in payload:
        payload = {key: value for key, value in payload.items() if key != "check"}
    return payload


def as_before_points(text):
    """An answer as it was before score_points and block_reason (feature wishes W2 and W1 of 2026-11-20) and the
    analysis mode (step 5b of the result design, 2026-11-28) and the rule of each finding (answer 2): without those keys
    and without the sum of the points in
    its reasons, so the pins taken before them still hold; and as before steps 2 and 3 of the result design
    (_as_before_steps_2_and_3)"""
    payload = json.loads(text)
    added = {"score_points", "block_reason", "analysis_mode"}
    # and before the records of cuts (design K3: skips, and the count and bound of the MCP answers), in a write's check
    # too
    # and before the count and bound of the notes (design K6, C2c: skipped_checks_count, skipped_checks_omitted)
    skips, stripped = ("skips", "skips_count", "skips_omitted", "skipped_checks_count", "skipped_checks_omitted"), False
    if isinstance(payload, dict):
        for part in (payload, payload.get("check")):
            for key in skips if isinstance(part, dict) else ():
                stripped = part.pop(key, None) is not None or stripped
    if not isinstance(payload, dict) or not (added & set(payload) or _POINTS.search(text) or '"rule_id"' in text):
        return json.dumps(payload, indent=2, ensure_ascii=False) if stripped else text
    payload = _as_before_steps_2_and_3(payload)
    if isinstance(payload.get("violations"), list):  # and before the rule of each finding (the designer's answer 2)
        payload["violations"] = [{key: value for key, value in item.items() if key not in ("rule_id", "rule_source")}
                                 if isinstance(item, dict) else item for item in payload["violations"]]
    for key in added:
        payload.pop(key, None)
    payload = {key: _POINTS.sub("", value) if isinstance(value, str) else value for key, value in payload.items()}
    return json.dumps(payload, indent=2, ensure_ascii=False)


class Session:
    def __init__(self, kind, root, monkeypatch, start):
        self._ids = iter(range(100, 10_000))
        if kind == "env":
            monkeypatch.setenv("HEADRACE_PROJECT", str(root))
            self.client = Client()
            self.client.send(initialize(roots=False), INITIALIZED)
            assert self.client.recv()["id"] == 1
        else:
            monkeypatch.delenv("HEADRACE_PROJECT", raising=False)
            start.mkdir(parents=True, exist_ok=True)
            monkeypatch.chdir(start)
            self.client = Client()
            self.client.send(initialize(), INITIALIZED)
            assert self.client.recv()["id"] == 1
            request = self.client.recv()
            assert request["method"] == "roots/list"
            self.client.send(roots_answer(request, root))

    def result(self, tool, arguments):
        """The whole result of the tool's answer (its envelope), as the server wrote it"""
        self.client.send(call(next(self._ids), tool, arguments))
        return self.client.recv(timeout=60)["result"]

    def text(self, tool, arguments):
        """The text of the tool's answer, as the server wrote it"""
        return self.result(tool, arguments)["content"][0]["text"]

    def ask(self, tool, arguments):
        return json.loads(self.text(tool, arguments))

    def close(self):
        self.client.close()


def arguments(tool, path, code=BAD, written=None):
    """The arguments of tool for the file at path (safe_write: for the file written, beside it by default)"""
    if tool == "check_file":
        return {"file_path": path}
    if tool == "check_dependency":
        return {"source": path, "target": TARGET}
    if tool == "check_project":
        return {"path": path}
    if tool == "enforcement_check":
        return {"file_path": path, "content": code}
    if tool == "safe_write":
        return {"file_path": written or path.rsplit("/", 1)[0] + "/written.py", "content": code}
    return {"file_path": path, "code": code}
