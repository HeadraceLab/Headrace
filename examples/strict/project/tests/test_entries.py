from ledger.entries import make_entry


def test_make_entry_keeps_the_amount():
    assert make_entry("cash", 5).amount == 5
