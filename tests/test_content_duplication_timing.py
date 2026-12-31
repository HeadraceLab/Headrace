"""Design test B-11 (timing test 3 of design section 8): a checked file of N identical functions against 4N, with
many times as many partners in the scan results, takes linear time (grouping, the shared head of a group and the cap)

The repository's form: the fastest of 5 runs, four times the input in at most 8 times the time, the baseline counted
as at least 100 milliseconds. Each small input takes more than those 100 milliseconds, so the ratio is a real bound:
work per member that grows with the group (the shared head worked out again, the mates looked for in the whole group)
makes four times the group cost sixteen times as much and fails it.

The checked file is JavaScript with its ranges given, so the measurement holds no parse of a large syntax tree (whose
cost grows faster than the input once the collector has a large heap to walk). With distinct names the group grows past
the file's record bound (MAX_CONTENT_HASHES, lifted here) to 9,600, with two partners per function. With one name the
group keeps the record bound, at most 1,000 functions, in one case, and forty partners per function carry the baseline
instead; in the other the bound is lifted and the group of one name grows to 9,600 with two partners per function
(follow-up item 20): the shared head keeps at most three functions of each short name, so it stays short when one name
fills the group, and looking for a member's mates in it costs the same whatever the size of the group.
"""

import pytest

from headrace import content_hash
from headrace.checkers.duplication import DuplicationChecker
from headrace.content_hash import function_hashes
from _timing import fastest_and_result as _best

JS = '''function {name}(items, limit) {{
  let total = 0;
  const seen = new Set();
  for (const item of items) {{
    if (seen.has(item.key)) {{ continue; }}
    seen.add(item.key);
    total += item.size * 2;
    if (total > limit) {{ return total; }}
  }}
  return total;
}}
'''


def _ratio(small, large, what):
    assert large < 8 * max(small, 0.1), f"{what}: {large:.3f}s for four times the input, {small:.3f}s"


def _case(count, same_name, partners):
    names = ["upload" if same_name else f"copy_{index}" for index in range(count)]
    code = "\n".join(JS.format(name=name) for name in names)
    ranges = [(name, 1 + index * 12, 11) for index, name in enumerate(names)]
    record = function_hashes(JS.format(name="other"), "javascript", [("other", 1, 11)]).records[0]
    files = [{"path": f"src/p{index:06d}.js", "content_hashes": [list(record)]} for index in range(partners * count)]
    return code, ranges, {"files": files}


# (functions of the checked file, partners per function) of the small input, by (same_name, record bound lifted)
SIZES = {(False, True): (2400, 2), (True, False): (250, 40), (True, True): (2400, 2)}


@pytest.mark.parametrize("same_name, lifted", list(SIZES))
def test_a_large_group_in_one_file_is_checked_in_linear_time(same_name, lifted, monkeypatch):
    if lifted:
        monkeypatch.setattr(content_hash, "MAX_CONTENT_HASHES", 10 ** 6)
    count, partners = SIZES[(same_name, lifted)]

    def measure(count):
        code, ranges, project_map = _case(count, same_name, partners)

        def run():
            # A new checker each run, so the index is built in every measurement
            return DuplicationChecker("javascript").check_content(code, project_map, "src/a.js", ranges=ranges)
        return _best(run)

    small, found = measure(count)
    assert len(found) == 10 and found[-1].message.endswith(f"({count - 10} more functions of this file have the same "
                                                           "body as others)")
    large, found = measure(4 * count)
    others = 4 * count * partners + (0 if same_name else 4 * count - 1)
    assert len(found) == 10 and f"and others ({others} in all)" in found[0].message
    _ratio(small, large, f"a group of {4 * count} against {count} (same name: {same_name}, bound lifted: {lifted})")


# one short name fills the group, two others come late and in between (follow-up item 20)
MIXED = ["upload"] * 5 + ["send"] + ["upload"] * 2 + ["store"] + ["send"] * 4 + ["upload", "store"]


def test_the_mates_of_a_group_one_name_dominates_are_the_first_of_the_other_names():
    """Each function of a group is listed with the first three functions of the group, in source order, whose short
    name differs from its own, as a full pass over the group finds them, also when the head of the group keeps only
    three functions of a name. Mutant: a head of the first six functions, whatever their names"""
    code = "\n".join(JS.format(name=name) for name in MIXED)
    ranges = [(name, 1 + index * 12, 11) for index, name in enumerate(MIXED)]
    found = DuplicationChecker("javascript", {"content": {"max_findings": 100}}).check_content(
        code, {"files": []}, "src/a.js", ranges=ranges)
    assert len(found) == len(MIXED)
    for index, (name, violation) in enumerate(zip(MIXED, found)):
        mates = [(other, 1 + spot * 12) for spot, other in enumerate(MIXED) if other != name][:3]
        listed = ", ".join(f"'{other}' in src/a.js:{line}" for other, line in mates)
        total = sum(1 for other in MIXED if other != name)
        expected = listed + (f" and others ({total} in all)" if total > 3 else "")
        assert violation.line == 1 + index * 12
        assert violation.message.endswith(f"has the same body as {expected}"), violation.message
