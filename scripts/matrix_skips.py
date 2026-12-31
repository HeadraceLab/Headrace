"""The two tables scripts/test-matrix.sh prints at its end: the skips by reason, with the lanes each occurs in, and the
tests skipped in every lane, which ran in no lane of the run.

    python -I scripts/matrix_skips.py <lane>=<log> ...

Each log is a lane's whole pytest output (run with -rs, so that pytest's short summary has a line
`SKIPPED [<count>] <file>:<line>: <reason>` for each place a test skipped); the lanes are given in the order the
matrix prints them. A lane whose log ends without pytest's summary line (it could not be set up, or its container did
not start) is named as not read, and the second table is then not made, since a test that skipped in every other lane
may have run there. Reading the logs is all this script does: it writes nothing, and its exit status is 0 unless its
arguments are wrong (2). The matrix's own exit status does not depend on it.
"""
import collections
import re
import sys

SKIPPED = re.compile(r"^SKIPPED \[(\d+)\] (.+?):(\d+): (.*)$")
SUMMARY = re.compile(r"^=*\s*((?:\d+ [a-z]+(?:, )?)+) in [0-9.]+s")


def read_lane(path):
    """([(count, file, line, reason)], the lane's 'skipped' count) of a lane's log, or None when the log does not end
    with pytest's summary line"""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = [line.rstrip("\n") for line in handle]
    except OSError:
        return None
    last = next((line for line in reversed(lines) if line.strip()), "")
    summary = SUMMARY.match(last.strip())
    if not summary:
        return None
    counts = {word: int(number) for number, word in re.findall(r"(\d+) ([a-z]+)", summary.group(1))}
    rows = []
    for line in lines:
        found = SKIPPED.match(line)
        if found:
            rows.append((int(found.group(1)), found.group(2), found.group(3), found.group(4).strip()))
    return rows, counts.get("skipped", 0)


def lanes_named(group, every):
    """How the lanes of a group are named: every lane, every lane but a few, or each by name"""
    if len(group) == len(every):
        return "every lane (%d)" % len(every)
    missing = [name for name in every if name not in group]
    if len(missing) <= 3 < len(group):
        return "every lane but %s (%d)" % (", ".join(missing), len(group))
    return ", ".join(group)


def by_reason(lanes, rows_of):
    """The lines of the first table: the reasons grouped by the lanes they occur in, the largest groups first; a reason
    with the same count in each lane of its group gives that count, else the usual count and the lanes that differ"""
    counts_of = collections.defaultdict(collections.Counter)
    for name in lanes:
        for count, _, _, reason in rows_of[name]:
            counts_of[reason][name] += count
    groups = collections.defaultdict(list)
    for reason, counts in counts_of.items():
        groups[tuple(name for name in lanes if counts[name])].append((reason, counts))
    lines = []
    for group in sorted(groups, key=lambda g: (-len(g), [lanes.index(name) for name in g])):
        rows = sorted(groups[group], key=lambda row: (-max(row[1].values()), row[0]))
        totals = [sum(counts[name] for _, counts in rows) for name in group]
        total = "%d each" % totals[0] if len(set(totals)) == 1 else "%d to %d" % (min(totals), max(totals))
        lines.append("  in %s: %d %s, %s" % (lanes_named(group, lanes), len(rows), "reason" if len(rows) == 1 else "reasons",
                                              total))
        for reason, counts in rows:
            values = [counts[name] for name in group]
            usual = collections.Counter(values).most_common(1)[0][0]
            others = collections.defaultdict(list)
            for name in group:
                if counts[name] != usual:
                    others[counts[name]].append(name)
            but = " [but %s]" % "; ".join("%d in %s" % (count, ", ".join(names))
                                          for count, names in sorted(others.items())) if others else ""
            lines.append("    %5d  %s%s" % (usual, reason, but))
    return lines, len(counts_of)


def nowhere(lanes, rows_of):
    """[(count, reason)] of the places every lane skipped for the same reason, each counted by its smallest lane"""
    per_lane = []
    for name in lanes:
        places = collections.Counter()
        for count, path, line, reason in rows_of[name]:
            places[(path, line, reason)] += count
        per_lane.append(places)
    reasons = collections.Counter()
    for place in set(per_lane[0]).intersection(*per_lane[1:]) if per_lane else ():
        reasons[place[2]] += min(places[place] for places in per_lane)
    return sorted(((count, reason) for reason, count in reasons.items()), key=lambda row: (-row[0], row[1]))


def tables(pairs):
    """The lines of the two tables for [(lane, log)]"""
    rows_of, skipped, unread = {}, {}, []
    for name, path in pairs:
        lane = read_lane(path)
        if lane is None:
            unread.append(name)
        else:
            rows_of[name], skipped[name] = lane
    lanes = [name for name, _ in pairs if name in rows_of]
    lines, reasons = by_reason(lanes, rows_of)
    not_read = ["  not read: %s (the log ends without pytest's summary line)" % ", ".join(unread)] if unread else []
    mismatch = ["  CHECK: %s: the SKIPPED lines add up to %d, its summary line says %d skipped" % (
        name, sum(row[0] for row in rows_of[name]), skipped[name])
        for name in lanes if sum(row[0] for row in rows_of[name]) != skipped[name]]
    if lines:
        out = ["skips by reason (count per lane; %d %s; the SKIPPED lines of each lane's log):" % (
            reasons, "reason" if reasons == 1 else "reasons")] + not_read + lines + mismatch
        if not mismatch:
            out.append("  check: in each of these %d lanes the reasons' counts add up to the lane's 'skipped'."
                       % len(lanes))
    else:
        out = ["skips by reason: none in the %d %s read" % (len(lanes), "lane" if len(lanes) == 1 else "lanes")]
        out += not_read + mismatch
    if unread or not lanes:
        out.append("tests run in no lane (skipped in every lane): not made, since %s" % (
            "no lane was read" if not lanes else "not every lane was read"))
        return out
    found = nowhere(lanes, rows_of)
    if not found:
        out.append("tests run in no lane (skipped in every lane): none")
        return out
    out.append("tests run in no lane (skipped in every lane at the same place for the same reason; %d by the smallest "
               "lane's count; places, not test names):" % sum(count for count, _ in found))
    out += ["    %5d  %s" % (count, reason) for count, reason in found]
    return out


def main(argv):
    pairs = [arg.split("=", 1) for arg in argv[1:]]
    if not pairs or any(len(pair) != 2 or not all(pair) for pair in pairs):
        print(__doc__, file=sys.stderr)
        return 2
    print("\n".join(tables([(name, path) for name, path in pairs])))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
