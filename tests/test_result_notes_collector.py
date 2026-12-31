"""The collector of notes in hand (line R-C; the lead's ruling A of 2026-12-18 and its four conditions): a check has a
collector of its own; a check within a check collects its own notes and gives them to the outer one when it ends; the
notes of a result come in a stable order whatever thread handed them first; several threads may hand notes at once;
a kept thing hands its kept notes to the collector in hand."""
import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor

from headrace.result_notes import check_in_hand, hand, note_in_hand, notes_in_hand


def test_a_check_within_a_check_has_a_collector_of_its_own_and_gives_its_notes_to_the_outer_one():
    """Inside the inner check only its own notes are given (a file's result inside a directory check does not show what
    other files' checks collected before it); when it ends the outer one has both"""
    with check_in_hand():
        assert note_in_hand("outer words")
        with check_in_hand():
            assert note_in_hand("inner words")
            assert notes_in_hand() == ("inner words",)
        assert notes_in_hand() == ("inner words", "outer words")
    assert notes_in_hand() == ()
    assert note_in_hand("no check") is False


def test_the_notes_in_hand_come_in_one_order_whatever_order_they_were_handed_in():
    with check_in_hand():
        for text in ["zeta", "alpha", "mu", "alpha"]:
            note_in_hand(text)
        assert notes_in_hand() == ("alpha", "mu", "zeta")


def test_a_kept_thing_hands_its_notes_to_the_collector_in_hand_and_to_none_outside_one():
    assert hand(("kept one", "kept two")) is False
    with check_in_hand():
        assert hand(("kept two", "kept one")) is True
        assert notes_in_hand() == ("kept one", "kept two")


def test_several_threads_hand_notes_to_one_collector_at_once():
    """The pool's threads run in the context of the check that started them (copied once per task): every note
    reaches the one collector, none twice, and the order is the same as with one thread"""
    barrier = threading.Barrier(8)

    def task(number):
        barrier.wait()
        for index in range(200):
            note_in_hand(f"note {number:02d}-{index:03d}")
            note_in_hand("a note every thread hands")

    with check_in_hand():
        with ThreadPoolExecutor(max_workers=8) as pool:
            for future in [pool.submit(contextvars.copy_context().run, task, n) for n in range(8)]:
                future.result()
        found = notes_in_hand()
    expected = tuple(sorted([f"note {n:02d}-{i:03d}" for n in range(8) for i in range(200)]
                            + ["a note every thread hands"]))
    assert found == expected


def test_two_readers_of_one_file_that_say_two_things_make_two_notes():
    """The collector keeps a note per sentence, not per file: the second reader's words do not replace the first's
    (k-04 of the short look, in the collector's form)"""
    first = "cannot read composer.json: not a regular file; its autoload tables are not used to tell the project's languages"
    second = "cannot read composer.json: not a regular file; its autoload tables are not used to resolve PHP imports"
    with check_in_hand():
        note_in_hand(first)
        note_in_hand(second)
        assert notes_in_hand() == (second, first)


def test_a_check_within_a_check_starts_with_the_kept_things_handed_to_the_outer_one():
    """A kept thing handed to the call (hand) is used by every check in it: an inner check names its notes; what the
    outer one's other checks met (note_in_hand) is not the inner one's"""
    with check_in_hand():
        hand(("kept by the scan",))
        with check_in_hand():
            note_in_hand("met by the first file")
        with check_in_hand():
            assert notes_in_hand() == ("kept by the scan",)
        assert notes_in_hand() == ("kept by the scan", "met by the first file")


def test_the_outer_result_names_a_kept_things_note_that_only_an_inner_check_used():
    """One path for an inner check's notes to its outer check, the one of condition 1: given when the inner ends (brief
    w73, ruling 5; the fourth look's o-02): a directory's result names the note of a kept thing that only a file's
    check used, and a sibling check that did not use it does not name it"""
    with check_in_hand():
        with check_in_hand():
            hand(("kept by the map one file's check used",))
        with check_in_hand():
            assert notes_in_hand() == ()
        assert notes_in_hand() == ("kept by the map one file's check used",)
