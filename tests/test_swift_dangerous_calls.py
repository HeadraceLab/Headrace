"""The hits of the dangerous Swift calls (checkers/dangerous_calls/swift.py): _swift_calls records them in a _SwiftHits,
which keeps the first name at each offset outside the #selector and #keyPath spans and reads the arguments of a call
(self-compliance design E-rest, section 5). The file is not named test_swift.py: that name would also count as the
test file of scan_entries/swift.py, which it does not test. The names are read through the module, so each test fails
on its own."""
from headrace.checkers.dangerous_calls import swift

MASKED = "x = f(a: 1, b) + #selector(g(h)) + #keyPath(k)"


def _hits():
    spans, _, excluded, starts = swift._swift_spans(MASKED)
    return swift._SwiftHits(MASKED, spans, excluded, starts)


def test_the_hits_start_empty_and_have_no_instance_dictionary():
    found = _hits()
    assert found.hits == {} and found.excluded == [(17, 31), (35, 45)] and found.starts == [17, 35]
    assert not hasattr(found, "__dict__")


def test_a_hit_keeps_the_first_name_at_its_offset_in_the_order_of_the_offsets_found():
    """Planted change: a later name replaces the first at the same offset"""
    found = _hits()
    found.hit(4, "shell")
    found.hit(2, "dynamic")
    found.hit(4, "loading")
    assert list(found.hits.items()) == [(4, "shell"), (2, "dynamic")]


def test_inside_excluded_takes_each_span_open_at_its_start_and_closed_at_its_end():
    """Planted change: the span's start counted as inside"""
    found = _hits()
    assert [found.inside_excluded(p) for p in (16, 17, 18, 31, 32, 35, 45, 46)] == \
        [False, False, True, True, False, False, True, False]


def test_a_hit_inside_a_selector_or_key_path_is_not_recorded():
    """Planted change: the excluded spans not consulted"""
    found = _hits()
    for position in (17, 20, 31, 40, 46):
        found.hit(position, "shell")
    assert sorted(found.hits) == [17, 46]


def test_call_arguments_reads_the_arguments_and_gives_an_empty_list_where_there_is_no_call():
    """Planted change: None returned where there is no call"""
    found = _hits()
    assert found.call_arguments(MASKED.index("(")) == [("a", 8, 10), (None, 11, 13)]
    assert found.call_arguments(0) == []
