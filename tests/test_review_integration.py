"""Post-merge follow-up fixes (items left over from the verifier reports)."""
import os
import time

from _timing import in_turn
from headrace.graph_json import GraphEdge, GraphJsonReader, GraphJsonVisualizer
from headrace.scanning import ProjectScanning


def _cycle(n):
    reader = GraphJsonReader(".")
    reader.edges = [GraphEdge(f"n{i}", f"n{(i + 1) % n}", "imports") for i in range(n)]
    return GraphJsonVisualizer(reader)


def test_large_cycle_mermaid_is_linear():
    """A cycle of 80,000 nodes takes at most 8 times the time of one of 20,000 (the fastest of five runs through
    tests/_timing.py, the two sizes taken in turn, the baseline counted as at least 100 ms; AZL-41: the absolute bound
    of 0.4 s for 20,000 nodes failed under load). Mutant: the nodes of the cycles deduplicated by a list"""
    small, large = _cycle(20000), _cycle(80000)
    assert small.generate_circular_mermaid().count(":::cyclic") == 20000
    took_small, took_large = in_turn(small.generate_circular_mermaid, large.generate_circular_mermaid)
    assert took_large < 8 * max(took_small, 0.1), (took_small, took_large)


def test_parallel_cache_detects_rewrite_with_restored_mtime(tmp_path):
    target = tmp_path / "m.py"
    target.write_text("def old_name():\n    return 1\n", encoding="utf-8")
    past = time.time() - 3600  # old enough to be past the race window in which freshly written files are not cached
    os.utime(target, (past, past))
    scanning = ProjectScanning(tmp_path, "python", gitignore=None)
    assert "old_name" in scanning.scan_parallel()["functions"]
    st = target.stat()
    time.sleep(0.01)
    target.write_text("def new_name():\n    return 1\n", encoding="utf-8")  # same size
    os.utime(target, ns=(st.st_atime_ns, st.st_mtime_ns))  # restore the modification time (cp -p / touch -r)
    assert target.stat().st_size == st.st_size and target.stat().st_mtime_ns == st.st_mtime_ns
    result = scanning.scan_parallel()
    assert "new_name" in result["functions"] and "old_name" not in result["functions"]
